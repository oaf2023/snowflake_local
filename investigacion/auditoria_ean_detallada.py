# ============================================================================
# Archivo         : investigacion/auditoria_ean_detallada.py
# Descripción     : Auditoría detallada de integridad de EAN en Snowflake.
#                   Desglosa productos por estado (ACTIVO/INACTIVO) y por su 
#                   condición frente al JOIN de EAN (ACEPTADO/RECHAZADO).
# Autor           : GitHub Copilot
# Fecha           : 2026-03-19
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Uso             : python investigacion/auditoria_ean_detallada.py
# ============================================================================

from __future__ import annotations

import os
import json
import logging
from pathlib import Path
from datetime import datetime
from decimal import Decimal, getcontext
import snowflake.connector
from typing import Any, Dict, List, Tuple

# ─── Precisión Decimal global (IEEE 754 / AGENTS.MD §5) ───────────────────────
getcontext().prec = 28

# ─── Rutas base ──────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.parent
CONFIG_PAISES = BASE_DIR / "config" / "paises_config.json"
REPORT_HTML = BASE_DIR / "investigacion" / "reporte_ean_detallado.html"

# ─── Logging ─────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)-7s %(message)s',
    datefmt='%H:%M:%S',
)
log = logging.getLogger("ean_det")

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

def auditoria_ean_detallada(conn, db_cns: str, schema_cns: str, v_pais: str):
    """
    Obtiene la matriz de Activos/No Activos vs Aceptados/Rechazados por EAN.
    """
    cursor = conn.cursor()
    
    query = f"""
    WITH PRODUCTOS AS (
        SELECT 
            LTRIM(REGEXP_REPLACE(UPPER(TRIM(CPRODUCTO)), '[^A-Za-z0-9]', ''), '0') AS CPRODUCTO_JOIN, 
            CPRODUCTO,
            COALESCE(EACTIVO, 0) as ACTIVO_VAL
        FROM {db_cns}.{schema_cns}.MAEGC_PRODUCTO
    ),
    EQUIVALENCIAS_EAN AS (
        SELECT DISTINCT LTRIM(REGEXP_REPLACE(UPPER(TRIM(CPRODUCTO)), '[^A-Za-z0-9]', ''), '0') AS CPRODUCTO_JOIN
        FROM {db_cns}.{schema_cns}.MAEGC_PRODUCTOEQUIV
        WHERE TRIM(UPPER(CEQUIVALENCIA)) IN ('EAN12','EAN13','EAN14','GLOBAL')
          AND (CPAIS IS NULL OR TRIM(CPAIS) = '' OR TRIM(CPAIS) = '{v_pais}')
    )
    SELECT 
        ACTIVO_VAL,
        IFF(E.CPRODUCTO_JOIN IS NULL, 0, 1) as TIENE_EAN,
        COUNT(*) as TOTAL
    FROM PRODUCTOS P
    LEFT JOIN EQUIVALENCIAS_EAN E ON P.CPRODUCTO_JOIN = E.CPRODUCTO_JOIN
    GROUP BY 1, 2
    ORDER BY 1 DESC, 2 DESC;
    """
    
    try:
        cursor.execute(query)
        rows = cursor.fetchall()
        
        # Estructura de respuesta
        res = {
            "activo_aceptado": 0,    # Activo y tiene EAN
            "activo_rechazado": 0,   # Activo y NO tiene EAN
            "inactivo_aceptado": 0,  # Inactivo y tiene EAN
            "inactivo_rechazado": 0  # Inactivo y NO tiene EAN
        }
        
        for r in rows:
            is_activo = (r[0] == 1)
            has_ean = (r[1] == 1)
            count = r[2]
            
            if is_activo and has_ean: res["activo_aceptado"] = count
            elif is_activo and not has_ean: res["activo_rechazado"] = count
            elif not is_activo and has_ean: res["inactivo_aceptado"] = count
            elif not is_activo and not has_ean: res["inactivo_rechazado"] = count
            
        return res
    except Exception as e:
        log.error(f"Error en auditoría detallada: {e}")
        return None

def generar_html(resultados: List[Dict[str, Any]]):
    """Genera el reporte HTML con la matriz de integridad."""
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    html = f"""
    <!DOCTYPE html>
    <html lang="es">
    <head>
        <meta charset="UTF-8">
        <title>Auditoría EAN Detallada - Matriz de Integridad</title>
        <style>
            body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: #f0f4f8; color: #333; margin: 40px; }}
            .container {{ max-width: 1200px; margin: auto; background: white; padding: 30px; border-radius: 15px; box-shadow: 0 10px 30px rgba(0,0,0,0.1); }}
            h1 {{ color: #2c3e50; border-bottom: 5px solid #3498db; padding-bottom: 15px; }}
            .summary-box {{ display: flex; gap: 20px; margin-bottom: 30px; }}
            .stat-card {{ flex: 1; padding: 20px; border-radius: 10px; color: white; text-align: center; }}
            .bg-blue {{ background: #3498db; }}
            .bg-green {{ background: #27ae60; }}
            .bg-red {{ background: #e74c3c; }}
            .bg-grey {{ background: #95a5a6; }}
            table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
            th, td {{ padding: 15px; border: 1px solid #dee2e6; text-align: center; }}
            th {{ background: #f8f9fa; color: #495057; }}
            .val-aceptado {{ color: #27ae60; font-weight: bold; background: #e8f5e9; }}
            .val-rechazado {{ color: #e74c3c; font-weight: bold; background: #fdead1; }}
            .total-row {{ font-weight: bold; background: #eef2f7; }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1>Auditoría Detallada EAN: Aceptados vs Rechazados</h1>
            <p><strong>Fecha Generación:</strong> {ahora}</p>
            <p>Este reporte segmenta la población total de productos de <code>MAEGC_PRODUCTO</code> cruzada con <code>MAEGC_PRODUCTOEQUIV</code>.</p>

            <table>
                <thead>
                    <tr>
                        <th rowspan="2">País</th>
                        <th colspan="2">PRODUCTOS ACTIVOS</th>
                        <th colspan="2">PRODUCTOS NO ACTIVOS</th>
                        <th rowspan="2">TOTAL GENERAL</th>
                    </tr>
                    <tr>
                        <th>Aceptados (Con EAN)</th>
                        <th>Rechazados (Sin EAN)</th>
                        <th>Aceptados (Con EAN)</th>
                        <th>Rechazados (Sin EAN)</th>
                    </tr>
                </thead>
                <tbody>
    """
    
    for r in resultados:
        total_pais = r['activo_aceptado'] + r['activo_rechazado'] + r['inactivo_aceptado'] + r['inactivo_rechazado']
        html += f"""
            <tr>
                <td><strong>{r['pais']}</strong></td>
                <td class="val-aceptado">{r['activo_aceptado']}</td>
                <td class="val-rechazado">{r['activo_rechazado']}</td>
                <td>{r['inactivo_aceptado']}</td>
                <td>{r['inactivo_rechazado']}</td>
                <td class="total-row">{total_pais}</td>
            </tr>
        """
        
    html += """
                </tbody>
            </table>

            <div style="margin-top: 30px; background: #e9ecef; padding: 20px; border-radius: 8px;">
                <h3>Definiciones:</h3>
                <ul>
                    <li><strong>Aceptados:</strong> Productos que poseen una equivalencia de tipo EAN12, EAN13, EAN14 o GLOBAL válida para el país.</li>
                    <li><strong>Rechazados:</strong> Productos que NO tienen ninguna de las equivalencias anteriores, lo que causa campos vacíos en el catálogo final.</li>
                    <li><strong>Activos:</strong> Registros con <code>EACTIVO = 1</code> en la tabla maestra.</li>
                </ul>
            </div>
        </div>
    </body>
    </html>
    """
    
    with open(REPORT_HTML, "w", encoding="utf-8") as f:
        f.write(html)
    log.info(f"Reporte detallado generado en: {REPORT_HTML}")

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
        log.info(f"Procesando auditoría detallada para {pais}...")
        try:
            conn = get_sf_connection(pais, config)
            db_cns = config[pais]['snowflake']['database_cns']
            sc_cns = config[pais]['snowflake']['schema_cns']
            
            res = auditoria_ean_detallada(conn, db_cns, sc_cns, v_pais)
            if res:
                res["pais"] = pais
                resultados.append(res)
            conn.close()
        except Exception as e:
            log.error(f"Error procesando {pais}: {e}")

    generar_html(resultados)

if __name__ == "__main__":
    main()
