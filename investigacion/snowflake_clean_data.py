# ============================================================================
# Archivo         : investigacion/snowflake_clean_data.py
# Descripción     : Script de limpieza masiva de datos en Snowflake para los
#                   esquemas de CHILE, COLOMBIA, ECUADOR y PERU.
#                   Aplica REGEXP_REPLACE(TRIM(campo), '[^A-Za-z0-9]', '') de 
#                   forma dinámica a campos clave para eliminar ruido y basura.
# Autor           : GitHub Copilot
# Fecha           : 2026-03-19
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Uso             : python investigacion/snowflake_clean_data.py
# ============================================================================

from __future__ import annotations

import os
import json
import logging
from pathlib import Path
from datetime import datetime
from decimal import Decimal, getcontext
import snowflake.connector

# ─── Precisión Decimal global (IEEE 754 / AGENTS.MD §5) ───────────────────────
getcontext().prec = 28

# ─── Rutas base ──────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.parent
CONFIG_PAISES = BASE_DIR / "config" / "paises_config.json"
REPORT_HTML = BASE_DIR / "investigacion" / "reporte_limpieza_snowflake.html"

# ─── Logging ─────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)-7s %(message)s',
    datefmt='%H:%M:%S',
)
log = logging.getLogger("sf_cleaner")

def get_sf_connection(pais: str, config: Dict[str, Any]) -> Any:
    """Establece conexión con Snowflake."""
    # Nota: Se asume que las credenciales de Snowflake están en el entorno
    # acorde a lo visto en otros scripts del workspace.
    return snowflake.connector.connect(
        user=os.getenv('SNOWFLAKE_USER'),
        password=os.getenv('SNOWFLAKE_PASSWORD'),
        account=os.getenv('SNOWFLAKE_ACCOUNT'),
        warehouse=os.getenv('SNOWFLAKE_WAREHOUSE'),
        database=config[pais]['snowflake']['database'],
        schema=config[pais]['snowflake']['schema_lnd']
    )

def limpiar_datos_snowflake(conn, database: str, schema: str, tabla: str, campos: List[str]):
    """Ejecuta UPDATE masivo para limpiar basura en Snowflake."""
    cursor = conn.cursor()
    set_clause = ", ".join([
        f"{c} = REGEXP_REPLACE(TRIM({c}), '[^A-Za-z0-9]', '')" for c in campos
    ])
    
    # Solo limpiar si tienen algo (evitar nulos si no es necesario)
    query = f"""
        UPDATE {database}.{schema}.{tabla}
        SET {set_clause}
        WHERE {campos[0]} IS NOT NULL AND {campos[0]} != ''
    """
    
    try:
        log.info(f"Limpiando {tabla} en {schema}...")
        cursor.execute(query)
        rows = cursor.rowcount
        return rows
    except Exception as e:
        log.error(f"Error limpiando {tabla}: {e}")
        return -1

def generar_reporte_html(resultados: List[Dict[str, Any]]):
    """Genera reporte de la operación de limpieza."""
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    html = f"""
    <!DOCTYPE html>
    <html lang="es">
    <head>
        <meta charset="UTF-8">
        <title>Reporte de Limpieza de Datos Snowflake</title>
        <style>
            body {{ font-family: 'Segoe UI', sans-serif; background: #f4f6f9; padding: 30px; }}
            .card {{ background: white; padding: 25px; border-radius: 8px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }}
            h1 {{ color: #2c3e50; border-bottom: 3px solid #3498db; }}
            table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
            th, td {{ padding: 12px; border: 1px solid #ddd; text-align: left; }}
            th {{ background: #3498db; color: white; }}
            .success {{ color: #27ae60; font-weight: bold; }}
            .error {{ color: #e74c3c; font-weight: bold; }}
        </style>
    </head>
    <body>
        <div class="card">
            <h1>Resumen de Limpieza Snowflake (Multi-País)</h1>
            <p><strong>Fecha:</strong> {ahora}</p>
            <table>
                <thead>
                    <tr><th>País</th><th>Esquema</th><th>Tabla</th><th>Filas Afectadas</th><th>Estado</th></tr>
                </thead>
                <tbody>
    """
    for r in resultados:
        status_cls = "success" if r['rows'] >= 0 else "error"
        status_txt = "OK" if r['rows'] >= 0 else "FALLÓ"
        html += f"""
            <tr>
                <td>{r['pais']}</td>
                <td>{r['schema']}</td>
                <td>{r['tabla']}</td>
                <td>{r['rows'] if r['rows'] >= 0 else 0}</td>
                <td class="{status_cls}">{status_txt}</td>
            </tr>
        """
    html += "</tbody></table></div></body></html>"
    
    with open(REPORT_HTML, "w", encoding="utf-8") as f:
        f.write(html)

def main():
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env")
    
    with open(CONFIG_PAISES, "r", encoding="utf-8") as f:
        config = json.load(f)
        
    paises = ["CHILE", "COLOMBIA", "ECUADOR", "PERU"]
    resultados = []
    
    # Definición de tablas y sus campos clave a limpiar (basado en el SP analizado)
    tareas = {
        "MAEGC_PRODUCTO": ["CPRODUCTO", "CLINEA", "CMARCA", "CCATEGORIA"],
        "MAEGC_PRODUCTOEQUIV": ["CPRODUCTO", "CPRODUCTOEQUIV", "CEQUIVALENCIA"]
    }

    for pais in paises:
        log.info(f"Conectando a Snowflake para {pais}...")
        try:
            conn = get_sf_connection(pais, config)
            # Limpiar en TODOS los esquemas configurados (LND, STG, CNS)
            p_config = config[pais]['snowflake']
            schemas = [
                (p_config.get('database'), p_config.get('schema_lnd')),
                (p_config.get('database_stg'), p_config.get('schema_stg')),
                (p_config.get('database_cns'), p_config.get('schema_cns'))
            ]
            
            for db, sc in schemas:
                if not db or not sc:
                    continue
                for tabla, campos in tareas.items():
                    rows = limpiar_datos_snowflake(conn, db, sc, tabla, campos)
                    resultados.append({
                        "pais": pais,
                        "schema": f"{db}.{sc}",
                        "tabla": tabla,
                        "rows": rows
                    })
            conn.close()
        except Exception as e:
            log.error(f"Error general en {pais}: {e}")
            resultados.append({"pais": pais, "schema": "N/A", "tabla": "N/A", "rows": -1})

    generar_reporte_html(resultados)
    log.info(f"Proceso concluido. Reporte en: {REPORT_HTML}")

if __name__ == "__main__":
    main()
