# ============================================================================
# Archivo         : investigacion/analizar_ruido_datos.py
# Descripción     : Analiza las tablas MAEGC_PRODUCTO y MAEGC_PRODUCTOEQUIV en busca
#                   de "ruido" o "basura" (espacios, caracteres especiales, nulos)
#                   que afecten los JOINs y la lógica del procedimiento
#                   USPGC_LISTARPRODUCTODETALLADOMACROS.
# Autor           : GitHub Copilot
# Fecha           : 2026-03-19
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Uso             : python investigacion/analizar_ruido_datos.py
# ============================================================================

from __future__ import annotations

import os
import sys
import json
import logging
import pyodbc
from pathlib import Path
from datetime import datetime
from decimal import Decimal, getcontext
from typing import Any, Dict, List, Tuple

# ─── Precisión Decimal global (IEEE 754 / AGENTS.MD §5) ───────────────────────
getcontext().prec = 28

# ─── Rutas base ──────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.parent
CONFIG_PAISES = BASE_DIR / "config" / "paises_config.json"
OUTPUT_HTML = BASE_DIR / "investigacion" / "reporte_ruido_datos.html"

# ─── Logging ─────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)-7s %(message)s',
    datefmt='%H:%M:%S',
)
log = logging.getLogger("analizador_ruido")

def get_connection(pais: str, config: Dict[str, Any]) -> Any:
    """Establece conexión con SQL Server."""
    cfg = config.get(pais, {}).get("sql", {})
    server = cfg.get("server")
    db = cfg.get("db")
    user = os.getenv(cfg.get("user_env", ""))
    pwd = os.getenv(cfg.get("password_env", ""))
    
    conn_str = f"DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={server};DATABASE={db};UID={user};PWD={pwd}"
    return pyodbc.connect(conn_str, timeout=10)

def analizar_tabla(cursor, tabla: str, campos: List[str]) -> List[Dict[str, Any]]:
    """Ejecuta queries de diagnóstico para detectar basura en los campos."""
    resultados = []
    for campo in campos:
        # 1. Detectar Espacios (Leading/Trailing)
        query_espacios = f"""
            SELECT COUNT(*) FROM {tabla} 
            WHERE {campo} LIKE ' %' OR {campo} LIKE '% '
        """
        cursor.execute(query_espacios)
        espacios = cursor.fetchone()[0]

        # 2. Detectar Caracteres Especiales (Solo alfanuméricos permitidos en el SP)
        # El SP usa REGEXP_REPLACE(..., '[^A-Za-z0-9]', '') en Snowflake, 
        # así que buscamos lo que NO sea eso en SQL Server.
        query_basura = f"""
            SELECT COUNT(*) FROM {tabla} 
            WHERE {campo} LIKE '%[^a-zA-Z0-9]%'
        """
        cursor.execute(query_basura)
        basura = cursor.fetchone()[0]

        # 3. Detectar Nulos
        query_nulos = f"""
            SELECT COUNT(*) FROM {tabla} 
            WHERE {campo} IS NULL OR {campo} = ''
        """
        cursor.execute(query_nulos)
        nulos = cursor.fetchone()[0]

        # 4. Longitud anomalía (ej: EAN13 con largo != 13)
        anomalia_largo = 0
        if "CPRODUCTOEQUIV" in campo:
            query_largo = f"""
                SELECT COUNT(*) FROM {tabla} 
                WHERE LEN(RTRIM(LTRIM({campo}))) NOT IN (12, 13, 14, 0)
            """
            cursor.execute(query_largo)
            anomalia_largo = cursor.fetchone()[0]

        resultados.append({
            "campo": campo,
            "con_espacios": espacios,
            "con_basura": basura,
            "nulos_vacios": nulos,
            "anomalia_largo": anomalia_largo
        })
    return resultados

def generar_html(data_final: Dict[str, Any]):
    """Genera el reporte HTML consolidado."""
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    html = f"""
    <!DOCTYPE html>
    <html lang="es">
    <head>
        <meta charset="UTF-8">
        <title>Reporte de Calidad y Ruido de Datos</title>
        <style>
            body {{ font-family: 'Segoe UI', Arial, sans-serif; background: #fdfdfe; color: #333; margin: 30px; }}
            .container {{ max-width: 1200px; margin: auto; }}
            h1 {{ color: #d32f2f; border-bottom: 4px solid #d32f2f; padding-bottom: 10px; }}
            .pais-section {{ background: white; border: 1px solid #ddd; padding: 20px; border-radius: 8px; margin-bottom: 30px; box-shadow: 0 4px 6px rgba(0,0,0,0.05); }}
            h2 {{ color: #1976d2; margin-top: 0; }}
            table {{ width: 100%; border-collapse: collapse; margin-top: 15px; }}
            th, td {{ border: 1px solid #ecf0f1; padding: 12px; text-align: center; }}
            th {{ background: #f5f5f5; color: #555; }}
            .warning {{ background-color: #fff3e0; color: #e65100; font-weight: bold; }}
            .critical {{ background-color: #ffebee; color: #b71c1c; font-weight: bold; }}
            .ok {{ color: #2e7d32; }}
            .summary {{ background: #e3f2fd; padding: 15px; border-left: 5px solid #2196f3; margin-bottom: 20px; }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1>Análisis de Ruido y Basura en Datos (SQL Server)</h1>
            <div class="summary">
                <p><strong>Objetivo:</strong> Identificar datos que rompen los JOINs o la lógica de EAN en el procedimiento de Snowflake.</p>
                <p><strong>Fecha Generación:</strong> {ahora}</p>
            </div>
    """

    for pais, tablas in data_final.items():
        html += f'<div class="pais-section"><h2>País: {pais}</h2>'
        for tabla_name, campos_res in tablas.items():
            html += f'<h3>Tabla: {tabla_name}</h3>'
            html += """<table>
                <thead>
                    <tr>
                        <th>Campo</th>
                        <th>Espacios Latentes</th>
                        <th>Caract. Especiales</th>
                        <th>Nulos / Vacíos</th>
                        <th>Anomalía Largo (EAN)</th>
                    </tr>
                </thead>
                <tbody>"""
            for res in campos_res:
                cls_esp = "warning" if res['con_espacios'] > 0 else "ok"
                cls_bas = "critical" if res['con_basura'] > 0 else "ok"
                cls_nul = "warning" if res['nulos_vacios'] > 0 else "ok"
                cls_lar = "critical" if res['anomalia_largo'] > 0 else "ok"
                
                html += f"""
                    <tr>
                        <td style="text-align:left;"><strong>{res['campo']}</strong></td>
                        <td class="{cls_esp}">{res['con_espacios']}</td>
                        <td class="{cls_bas}">{res['con_basura']}</td>
                        <td class="{cls_nul}">{res['nulos_vacios']}</td>
                        <td class="{cls_lar}">{res['anomalia_largo']}</td>
                    </tr>
                """
            html += "</tbody></table>"
        html += "</div>"

    html += """
        </div>
    </body>
    </html>
    """
    
    with open(OUTPUT_HTML, "w", encoding="utf-8") as f:
        f.write(html)
    log.info(f"Reporte de ruido generado en: {OUTPUT_HTML}")

def main():
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env")
    
    with open(CONFIG_PAISES, "r", encoding="utf-8") as f:
        config = json.load(f)
    
    paises_lista = ["CHILE", "COLOMBIA", "ECUADOR", "PERU"]
    data_final = {}

    for pais in paises_lista:
        log.info(f"Analizando ruido de datos en {pais}...")
        try:
            conn = get_connection(pais, config)
            cursor = conn.cursor()
            
            p_res = {
                "MAEGC_PRODUCTO": analizar_tabla(cursor, "MAEGC_PRODUCTO", ["CPRODUCTO", "DPRODUCTO", "CLINEA", "CMARCA"]),
                "MAEGC_PRODUCTOEQUIV": analizar_tabla(cursor, "MAEGC_PRODUCTOEQUIV", ["CPRODUCTO", "CPRODUCTOEQUIV", "CEQUIVALENCIA"])
            }
            data_final[pais] = p_res
            conn.close()
        except Exception as e:
            log.error(f"Error procesando {pais}: {e}")

    generar_html(data_final)

if __name__ == "__main__":
    main()
