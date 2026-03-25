# ============================================================================
# Archivo         : investigacion/contar_no_coincidencias_ean.py
# Descripción     : Analiza la pérdida de datos (no coincidencias) de EAN 
#                   durante el proceso de enriquecimiento de CAT_PRODUCTOS.
#                   Cruza MAEGC_PRODUCTO con MAEGC_PRODUCTOEQUIV en Snowflake
#                   para identificar cuántos productos se quedan sin EAN.
# Autor           : GitHub Copilot
# Fecha           : 2026-03-19
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Uso             : python investigacion/contar_no_coincidencias_ean.py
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
REPORT_HTML = BASE_DIR / "investigacion" / "reporte_fallos_ean.html"

# ─── Logging ─────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)-7s %(message)s',
    datefmt='%H:%M:%S',
)
log = logging.getLogger("ean_audit")

def get_sf_connection(pais: str, config: Dict[str, Any]) -> Any:
    """Establece conexión con Snowflake."""
    return snowflake.connector.connect(
        user=os.getenv('SNOWFLAKE_USER'),
        password=os.getenv('SNOWFLAKE_PASSWORD'),
        account=os.getenv('SNOWFLAKE_ACCOUNT'),
        warehouse=os.getenv('SNOWFLAKE_WAREHOUSE'),
        database=config[pais]['snowflake']['database'],
        schema=config[pais]['snowflake']['schema_lnd']
    )

def auditoria_ean_snowflake(conn, db_cns: str, schema_cns: str, v_pais: str):
    """
    Cuenta cuántos productos de MAEGC_PRODUCTO no tienen un EAN válido 
    siguiendo la lógica del SP (EAN12 -> EAN13 -> EAN14 -> GLOBAL).
    """
    cursor = conn.cursor()
    
    # Query que cuenta: 
    # 1. Total de productos activos
    # 2. Productos que NO hicieron match con ninguna de las equivalencias de EAN elegibles
    query = f"""
    WITH PRODUCTOS AS (
        SELECT LTRIM(REGEXP_REPLACE(UPPER(TRIM(CPRODUCTO)), '[^A-Za-z0-9]', ''), '0') AS CPRODUCTO_JOIN, CPRODUCTO
        FROM {db_cns}.{schema_cns}.MAEGC_PRODUCTO
        WHERE COALESCE(EACTIVO, 0) = 1
    ),
    EQUIVALENCIAS_EAN AS (
        SELECT DISTINCT LTRIM(REGEXP_REPLACE(UPPER(TRIM(CPRODUCTO)), '[^A-Za-z0-9]', ''), '0') AS CPRODUCTO_JOIN
        FROM {db_cns}.{schema_cns}.MAEGC_PRODUCTOEQUIV
        WHERE TRIM(UPPER(CEQUIVALENCIA)) IN ('EAN12','EAN13','EAN14','GLOBAL')
          AND (CPAIS IS NULL OR TRIM(CPAIS) = '' OR TRIM(CPAIS) = '{v_pais}')
    )
    SELECT 
        COUNT(P.CPRODUCTO) as TOTAL_PRODUCTOS,
        SUM(CASE WHEN E.CPRODUCTO_JOIN IS NULL THEN 1 ELSE 0 END) as SIN_EAN,
        ROUND((SUM(CASE WHEN E.CPRODUCTO_JOIN IS NULL THEN 1 ELSE 0 END) * 100.0) / NULLIF(COUNT(P.CPRODUCTO), 0), 2) as PORCENTAJE_FALLO
    FROM PRODUCTOS P
    LEFT JOIN EQUIVALENCIAS_EAN E ON P.CPRODUCTO_JOIN = E.CPRODUCTO_JOIN;
    """
    
    try:
        cursor.execute(query)
        res = cursor.fetchone()
        return {
            "total": res[0],
            "fallos": res[1],
            "porcentaje": res[2]
        }
    except Exception as e:
        log.error(f"Error en auditoría EAN: {e}")
        return {"total": 0, "fallos": 0, "porcentaje": 0, "error": str(e)}

def generar_html(resultados: List[Dict[str, Any]]):
    """Genera el reporte HTML de discrepancias de EAN."""
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    html = f"""
    <!DOCTYPE html>
    <html lang="es">
    <head>
        <meta charset="UTF-8">
        <title>Auditoría de Integridad EAN - CAT_PRODUCTOS</title>
        <style>
            body {{ font-family: 'Segoe UI', sans-serif; background: #fafafa; color: #333; padding: 20px; }}
            .container {{ max-width: 1000px; margin: auto; background: white; padding: 30px; border-radius: 12px; box-shadow: 0 5px 20px rgba(0,0,0,0.05); }}
            h1 {{ color: #1565c0; border-bottom: 3px solid #1565c0; padding-bottom: 10px; }}
            .card-info {{ background: #e3f2fd; border-left: 5px solid #1e88e5; padding: 15px; margin-bottom: 25px; }}
            table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
            th, td {{ padding: 15px; border: 1px solid #e0e0e0; text-align: center; }}
            th {{ background: #f5f5f5; font-weight: bold; color: #555; }}
            .risk-high {{ color: #d32f2f; font-weight: bold; background: #ffebee; }}
            .risk-low {{ color: #388e3c; font-weight: bold; background: #e8f5e9; }}
            .summary-footer {{ margin-top: 30px; font-size: 0.9em; color: #777; }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1>Reporte de No Coincidencias de EAN (Snowflake)</h1>
            <div class="card-info">
                <strong>Análisis de Integridad:</strong> Este reporte cuantifica cuántos productos activos en <code>MAEGC_PRODUCTO</code> pierden su identificación de EAN al intentar enriquecerse con <code>MAEGC_PRODUCTOEQUIV</code> bajo la lógica del procedimiento <code>USPGC_LISTARPRODUCTODETALLADOMACROS</code>.
            </div>
            <p><strong>Fecha de Ejecución:</strong> {ahora}</p>
            
            <table>
                <thead>
                    <tr>
                        <th>País</th>
                        <th>Esquema (CNS)</th>
                        <th>Total Productos Activos</th>
                        <th>Productos SIN EAN (No Match)</th>
                        <th>Tasa de Fallo (%)</th>
                    </tr>
                </thead>
                <tbody>
    """
    
    for r in resultados:
        risk_class = "risk-high" if r['porcentaje'] > 5 else "risk-low"
        html += f"""
            <tr>
                <td><strong>{r['pais']}</strong></td>
                <td>{r['schema']}</td>
                <td>{r['total']}</td>
                <td class="{risk_class}">{r['fallos']}</td>
                <td class="{risk_class}">{r['porcentaje']}%</td>
            </tr>
        """
        
    html += """
                </tbody>
            </table>
            
            <div class="summary-footer">
                * La lógica de matching incluye limpieza de caracteres no alfanuméricos y ceros a la izquierda (REGEXP_REPLACE + LTRIM).
                <br>Script generado por GitHub Copilot para auditoría de Datos Maestros.
            </div>
        </div>
    </body>
    </html>
    """
    
    with open(REPORT_HTML, "w", encoding="utf-8") as f:
        f.write(html)
    log.info(f"Reporte HTML guardado en: {REPORT_HTML}")

def main():
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env")
    
    with open(CONFIG_PAISES, "r", encoding="utf-8") as f:
        config = json.load(f)
        
    paises = {
        "CHILE": "CL",
        "COLOMBIA": "CO",
        "ECUADOR": "EC",
        "PERU": "PE"
    }
    resultados = []

    for pais, v_pais in paises.items():
        log.info(f"Auditando EAN para {pais}...")
        try:
            conn = get_sf_connection(pais, config)
            db_cns = config[pais]['snowflake']['database_cns']
            sc_cns = config[pais]['snowflake']['schema_cns']
            
            res = auditoria_ean_snowflake(conn, db_cns, sc_cns, v_pais)
            res.update({"pais": pais, "schema": f"{db_cns}.{sc_cns}"})
            resultados.append(res)
            conn.close()
        except Exception as e:
            log.error(f"Error procesando {pais}: {e}")
            resultados.append({"pais": pais, "schema": "ERROR", "total": 0, "fallos": 0, "porcentaje": 100})

    generar_html(resultados)

if __name__ == "__main__":
    main()
