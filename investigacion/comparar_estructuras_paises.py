# ============================================================================
# Archivo         : investigacion/comparar_estructuras_paises.py
# Descripción     : Compara las estructuras de las tablas (columnas, tipos, nullability)
#                   entre los cuatro países configurados en config_descarga.json.
#                   Genera un reporte HTML con las discrepancias encontradas.
# Autor           : GitHub Copilot
# Fecha           : 2026-03-19
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Uso             : python investigacion/comparar_estructuras_paises.py
# ============================================================================

from __future__ import annotations

import os
import sys
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple
from decimal import Decimal, getcontext

# Configurar precisión decimal (IEEE 754 / AGENTS.MD §5)
getcontext().prec = 28

# Rutas base
BASE_DIR = Path(__file__).parent.parent
CONFIG_DESCARGA = BASE_DIR / "config" / "config_descarga.json"
PAISES_CONFIG_FILE = BASE_DIR / "config" / "paises_config.json"
OUTPUT_DIR = BASE_DIR / "investigacion"
REPORT_HTML = OUTPUT_DIR / "reporte_comparativo_estructuras.html"

# Logging
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)-7s %(message)s',
    datefmt='%H:%M:%S',
)
log = logging.getLogger("comparador")

def cargar_configuraciones() -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Carga los archivos de configuración JSON."""
    with open(CONFIG_DESCARGA, "r", encoding="utf-8") as f:
        descarga = json.load(f)
    with open(PAISES_CONFIG_FILE, "r", encoding="utf-8") as f:
        paises = json.load(f)
    return descarga, paises

def obtener_tablas_unicas(config_descarga: Dict[str, Any]) -> Set[str]:
    """Extrae la lista de todas las tablas mencionadas en los países configurados."""
    tablas = set()
    paises_obj = config_descarga.get("paises_objetivo", {})
    for pais, data in paises_obj.items():
        tablas.update(data.get("tablas_a_procesar", []))
    return tablas

def get_connection_string(pais_name: str, paises_config: Dict[str, Any]) -> str:
    """Construye la cadena de conexión para el país dado."""
    cfg = paises_config.get(pais_name, {}).get("sql", {})
    server = cfg.get("server")
    db = cfg.get("db")
    user = os.getenv(cfg.get("user_env", ""))
    pwd = os.getenv(cfg.get("password_env", ""))
    
    # Intentar usar pymssql (común en este entorno)
    return f"DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={server};DATABASE={db};UID={user};PWD={pwd}"

def obtener_estructura_tabla(cursor, table_name: str) -> Dict[str, Dict[str, Any]]:
    """Consulta la metadata de la tabla en SQL Server."""
    query = f"""
    SELECT 
        COLUMN_NAME, 
        DATA_TYPE, 
        CHARACTER_MAXIMUM_LENGTH, 
        NUMERIC_PRECISION, 
        NUMERIC_SCALE, 
        IS_NULLABLE
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_NAME = '{table_name}'
    ORDER BY ORDINAL_POSITION
    """
    cursor.execute(query)
    columnas = {}
    for row in cursor.fetchall():
        columnas[row[0].upper()] = {
            "type": row[1],
            "length": row[2],
            "precision": row[3],
            "scale": row[4],
            "nullable": row[5]
        }
    return columnas

def generar_html(resultados: Dict[str, Dict[str, Any]], tablas: Set[str], paises_lista: List[str]):
    """Genera el reporte HTML comparativo."""
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    html = f"""
    <!DOCTYPE html>
    <html lang="es">
    <head>
        <meta charset="UTF-8">
        <title>Reporte Comparativo de Estructuras SQL</title>
        <style>
            body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #f4f7f6; color: #333; margin: 20px; }}
            h1, h2 {{ color: #2c3e50; border-bottom: 2px solid #3498db; padding-bottom: 10px; }}
            .container {{ max-width: 1200px; margin: auto; background: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }}
            table {{ border-collapse: collapse; width: 100%; margin-bottom: 30px; font-size: 0.9em; }}
            th, td {{ border: 1px solid #ddd; padding: 12px; text-align: left; }}
            th {{ background-color: #3498db; color: white; position: sticky; top: 0; }}
            tr:nth-child(even) {{ background-color: #f9f9f9; }}
            .mismatch {{ background-color: #ffcccc !important; color: #c0392b; font-weight: bold; }}
            .missing {{ background-color: #f9e79f !important; font-style: italic; }}
            .ok {{ color: #27ae60; }}
            .summary {{ margin-bottom: 20px; padding: 15px; background: #e8f4f8; border-left: 5px solid #3498db; }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1>Reporte Comparativo de Estructuras SQL Multi-País</h1>
            <div class="summary">
                <p><strong>Fecha de Generación:</strong> {ahora}</p>
                <p><strong>Países comparados:</strong> {", ".join(paises_lista)}</p>
                <p><strong>Total de tablas analizadas:</strong> {len(tablas)}</p>
            </div>
    """

    for tabla in sorted(tablas):
        html += f"<h2>Tabla: {tabla}</h2>"
        html += "<table><thead><tr><th>Columna</th>"
        for p in paises_lista:
            html += f"<th>{p} (Tipo, Largo, Null)</th>"
        html += "</tr></thead><tbody>"

        # Obtener todas las columnas únicas para esta tabla en todos los países
        todas_columnas = set()
        for p in paises_lista:
            if tabla in resultados[p]:
                todas_columnas.update(resultados[p][tabla].keys())
        
        for col in sorted(todas_columnas):
            row_html = f"<tr><td><strong>{col}</strong></td>"
            
            # Comparar valores base (el primero que encontremos)
            base_val = None
            for p in paises_lista:
                if tabla in resultados[p] and col in resultados[p][tabla]:
                    base_val = resultados[p][tabla][col]
                    break
            
            for p in paises_lista:
                if tabla not in resultados[p]:
                    row_html += "<td class='missing'>Tabla no existe</td>"
                elif col not in resultados[p][tabla]:
                    row_html += "<td class='missing'>Columna faltante</td>"
                else:
                    val = resultados[p][tabla][col]
                    # Construir string descriptivo
                    desc = f"{val['type']}({val['length'] or val['precision'] or ''}), {val['nullable']}"
                    
                    # Verificar si hay discrepancia con el valor base
                    is_mismatch = (val != base_val)
                    cell_class = "mismatch" if is_mismatch else "ok"
                    row_html += f"<td class='{cell_class}'>{desc}</td>"
            
            row_html += "</tr>"
            html += row_html
            
        html += "</tbody></table>"

    html += """
        </div>
    </body>
    </html>
    """
    
    with open(REPORT_HTML, "w", encoding="utf-8") as f:
        f.write(html)
    log.info(f"Reporte generado en: {REPORT_HTML}")

def main():
    import pyodbc
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env")
    
    log.info("Iniciando comparación de estructuras...")
    descarga, paises_cfg = cargar_configuraciones()
    tablas = obtener_tablas_unicas(descarga)
    paises_lista = ["CHILE", "COLOMBIA", "ECUADOR", "PERU"]
    
    resultados = {p: {} for p in paises_lista}
    
    for pais in paises_lista:
        log.info(f"Procesando país: {pais}")
        conn_str = get_connection_string(pais, paises_cfg)
        try:
            conn = pyodbc.connect(conn_str, timeout=10)
            cursor = conn.cursor()
            
            # Solo procesar tablas que este país tiene asignadas
            tablas_pais = descarga.get("paises_objetivo", {}).get(pais, {}).get("tablas_a_procesar", [])
            for t in tablas_pais:
                try:
                    resultados[pais][t] = obtener_estructura_tabla(cursor, t)
                except Exception as e:
                    log.error(f"Error al leer tabla {t} en {pais}: {e}")
            
            conn.close()
        except Exception as e:
            log.error(f"No se pudo conectar a {pais}: {e}")

    generar_html(resultados, tablas, paises_lista)
    log.info("Proceso completado.")

if __name__ == "__main__":
    main()
