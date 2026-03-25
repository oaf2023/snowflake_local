# ============================================================================
# Archivo         : investigacion/auditoria_integridad_multi_tabla.py
# Descripción     : Auditoría de integridad que analiza la pérdida de datos
#                   al realizar JOINS entre Producto, EAN, Línea y Marca.
# Autor           : GitHub Copilot
# Fecha           : 2026-03-19
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Uso             : python investigacion/auditoria_integridad_multi_tabla.py
# ============================================================================

from __future__ import annotations

import os
import json
import logging
from pathlib import Path
from datetime import datetime
from decimal import Decimal, getcontext
import snowflake.connector
from typing import Any, Dict, List

# ─── Precisión Decimal global (IEEE 754) ─────────────────────────────────────
getcontext().prec = 28

# ─── Rutas ───────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.parent
CONFIG_PAISES = BASE_DIR / "config" / "paises_config.json"
REPORT_HTML = BASE_DIR / "investigacion" / "reporte_integridad_multi_tabla.html"

logging.basicConfig(level=logging.INFO, format='[%(asctime)s] %(levelname)-7s %(message)s')
log = logging.getLogger("multi_integral")

def get_sf_connection(pais: str, config: Dict[str, Any]) -> Any:
    return snowflake.connector.connect(
        user=os.getenv('SNOWFLAKE_USER'),
        password=os.getenv('SNOWFLAKE_PASSWORD'),
        account=os.getenv('SNOWFLAKE_ACCOUNT'),
        warehouse=os.getenv('SNOWFLAKE_WAREHOUSE'),
        database=config[pais]['snowflake']['database'],
        schema=config[pais]['snowflake']['schema_lnd']
    )

def ejecutar_auditoria_completa(conn, db_cns: str, sc_cns: str, v_pais: str):
    """
    Analiza la integridad de Producto cruzado con EAN, LINEA y MARCA.
    """
    cursor = conn.cursor()
    
    # Query que verifica la existencia de relaciones en cascada
    query = f"""
    WITH BASE_PRODUCTOS AS (
        SELECT 
            LTRIM(REGEXP_REPLACE(UPPER(TRIM(CPRODUCTO)), '[^A-Za-z0-9]', ''), '0') AS CPRODUCTO_JOIN,
            TRIM(UPPER(CLINEA)) as CLINEA_JOIN,
            TRIM(UPPER(CMARCA)) as CMARCA_JOIN,
            COALESCE(EACTIVO, 0) as ACTIVO_VAL
        FROM {db_cns}.{sc_cns}.MAEGC_PRODUCTO
    ),
    EQUIV_EAN AS (
        SELECT DISTINCT LTRIM(REGEXP_REPLACE(UPPER(TRIM(CPRODUCTO)), '[^A-Za-z0-9]', ''), '0') AS CPRODUCTO_JOIN
        FROM {db_cns}.{sc_cns}.MAEGC_PRODUCTOEQUIV
        WHERE TRIM(UPPER(CEQUIVALENCIA)) IN ('EAN12','EAN13','EAN14','GLOBAL')
          AND (CPAIS IS NULL OR TRIM(CPAIS) = '' OR TRIM(CPAIS) = '{v_pais}')
    ),
    LINEAS AS (
        SELECT DISTINCT TRIM(UPPER(CLINEA)) as CLINEA_JOIN FROM {db_cns}.{sc_cns}.MAEGC_LINEA
    ),
    MARCAS AS (
        SELECT DISTINCT TRIM(UPPER(CMARCA)) as CMARCA_JOIN FROM {db_cns}.{sc_cns}.MAEGC_MARCA
    )
    SELECT 
        P.ACTIVO_VAL,
        IFF(E.CPRODUCTO_JOIN IS NULL, 0, 1) as HAS_EAN,
        IFF(L.CLINEA_JOIN IS NULL, 0, 1) as HAS_LINEA,
        IFF(M.CMARCA_JOIN IS NULL, 0, 1) as HAS_MARCA,
        COUNT(*) as TOTAL
    FROM BASE_PRODUCTOS P
    LEFT JOIN EQUIV_EAN E ON P.CPRODUCTO_JOIN = E.CPRODUCTO_JOIN
    LEFT JOIN LINEAS L ON P.CLINEA_JOIN = L.CLINEA_JOIN
    LEFT JOIN MARCAS M ON P.CMARCA_JOIN = M.CMARCA_JOIN
    GROUP BY 1, 2, 3, 4
    ORDER BY 1 DESC, 2 DESC, 3 DESC, 4 DESC;
    """
    
    try:
        cursor.execute(query)
        rows = cursor.fetchall()
        
        datos = []
        for r in rows:
            datos.append({
                "activo": "SÍ" if r[0] == 1 else "NO",
                "ean": "OK" if r[1] == 1 else "MISSING",
                "linea": "OK" if r[2] == 1 else "MISSING",
                "marca": "OK" if r[3] == 1 else "MISSING",
                "total": r[4]
            })
        return datos
    except Exception as e:
        log.error(f"Error auditoría multi-tabla: {e}")
        return []

def generar_html(resultados_paises: Dict[str, List[Dict[str, Any]]]):
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>Auditoría de Integridad Multi-Tabla (EAN, Línea, Marca)</title>
        <style>
            body {{ font-family: sans-serif; background: #f4f7f6; padding: 20px; }}
            .card {{ background: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); margin-bottom: 30px; }}
            h1, h2 {{ color: #2c3e50; }}
            table {{ width: 100%; border-collapse: collapse; margin-top: 10px; }}
            th, td {{ padding: 10px; border: 1px solid #ddd; text-align: center; }}
            th {{ background: #34495e; color: white; }}
            .ok {{ color: green; font-weight: bold; }}
            .missing {{ color: red; font-weight: bold; }}
            .total-destacado {{ font-size: 1.1em; background: #ffffd1; }}
        </style>
    </head>
    <body>
        <h1>Auditoría de Integridad Multi-Tabla</h1>
        <p>Reporte generado el {ahora}. Analiza la disponibilidad de relaciones mandatorias en el SP de Productos.</p>
    """
    
    for pais, data in resultados_paises.items():
        html += f"""
        <div class="card">
            <h2>País: {pais}</h2>
            <table>
                <thead>
                    <tr>
                        <th>Producto Activo</th>
                        <th>Estado EAN</th>
                        <th>Estado Línea</th>
                        <th>Estado Marca</th>
                        <th>Cantidad Productos</th>
                    </tr>
                </thead>
                <tbody>
        """
        for d in data:
            html += f"""
                <tr>
                    <td>{d['activo']}</td>
                    <td class="{'ok' if d['ean']=='OK' else 'missing'}">{d['ean']}</td>
                    <td class="{'ok' if d['linea']=='OK' else 'missing'}">{d['linea']}</td>
                    <td class="{'ok' if d['marca']=='OK' else 'missing'}">{d['marca']}</td>
                    <td class="total-destacado">{d['total']}</td>
                </tr>
            """
        html += "</tbody></table></div>"
        
    html += "</body></html>"
    
    with open(REPORT_HTML, "w", encoding="utf-8") as f:
        f.write(html)
    log.info(f"Reporte multi-tabla generado en: {REPORT_HTML}")

def main():
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env")
    
    with open(CONFIG_PAISES, "r", encoding="utf-8") as f:
        config = json.load(f)
        
    paises_map = {"CHILE": "CL", "COLOMBIA": "CO", "ECUADOR": "EC", "PERU": "PE"}
    total_res = {}

    for pais, cod in paises_map.items():
        log.info(f"Auditoría multi-tabla: {pais}")
        try:
            conn = get_sf_connection(pais, config)
            db_cns = config[pais]['snowflake']['database_cns']
            sc_cns = config[pais]['snowflake']['schema_cns']
            
            total_res[pais] = ejecutar_auditoria_completa(conn, db_cns, sc_cns, cod)
            conn.close()
        except Exception as e:
            log.error(f"Falla {pais}: {e}")

    generar_html(total_res)

if __name__ == "__main__":
    main()
