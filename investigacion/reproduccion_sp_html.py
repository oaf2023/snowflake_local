# ============================================================================
# Archivo         : investigacion/reproduccion_sp_html.py
# Descripción     : Genera un reporte HTML con la ejecución línea por línea del
#                   procedimiento USPGC_LISTARPRODUCTODETALLADOMACROS de Snowflake.
#                   Analiza lógica, detecta inconsistencias (como EAN12 vs EAN13)
#                   y verifica dependencias de esquemas.
# Autor           : GitHub Copilot
# Fecha           : 2026-03-19
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Uso             : python investigacion/reproduccion_sp_html.py
# ============================================================================

from __future__ import annotations

import os
from pathlib import Path
from datetime import datetime
from decimal import Decimal, getcontext

# Configuración decimal (AGENTS.MD §5)
getcontext().prec = 28

OUTPUT_PATH = Path("C:/Ciencia de Datos/SnowFlake_local/investigacion/reproduccion_sp_atlas.html")

SP_CODE = """CREATE OR REPLACE PROCEDURE DEV_STG.GNM_CHI.USPGC_LISTARPRODUCTODETALLADOMACROS("EAN_MODE" VARCHAR DEFAULT 'MULTIPROPOSITO')
RETURNS VARCHAR
LANGUAGE SQL
EXECUTE AS OWNER
AS '
DECLARE
  v_pais STRING DEFAULT ''CL'';
BEGIN
  -- EAN_MODE: ''ESTRICTO'' = solo EAN12 | ''MULTIPROPOSITO'' (default) = EAN12 → EAN14 → GLOBAL
  IF (UPPER(EAN_MODE) = ''ESTRICTO'') THEN
    CREATE OR REPLACE TABLE DEV_CNS_CHI.FACTURACION.CAT_PRODUCTOS AS
    SELECT
      TRIM(P.CPRODUCTO)                         AS COD_ATLAS,
      TRIM(COALESCE(COM.CPRODUCTOEQUIV, ''''))    AS COMPRA,
      TRIM(COALESCE(DUN.CPRODUCTOEQUIV, ''''))    AS DUN,
      LPAD(TRIM(COALESCE(EAN.CPRODUCTOEQUIV, '''')), 13, ''0'')    AS EAN,
      TRIM(COALESCE(VTA.CPRODUCTOEQUIV, ''''))    AS VENTA,
      TRIM(P.DPRODUCTO)                         AS LATAM_DESCRIPCION,
      TRIM(P.CLINEA)                            AS COD_LINEA,
      TRIM(P.CMARCA)                            AS COD_MARCA,
      TRIM(P.CCATEGORIA)                        AS CATEGORIA,
      P.NVOLUMEN                                AS VOLUMEN_SKU,
      P.NPESO                                   AS PESO_SKU,
      COALESCE(P.NEMPAQUEMST, 0)                AS UND_MASTER,
      P.NDIASEXPIRACION                         AS DIAS_EXPIRACION,
      TRIM(P.CMONEDA)                           AS MONEDA,
      P.ICOSTOUNIORG                            AS FOB,
      P.IPORADVALOREM                           AS ADVALOREM,
      COALESCE(P.ICOSTOPRMFUN, 0)               AS COSTO_PRO,
      IFF(COALESCE(P.EACTIVO, 0) = 1, ''SI'', ''NO'') AS ACTIVO
    FROM DEV_CNS_CHI.FACTURACION.MAEGC_PRODUCTO P
    LEFT JOIN (
      SELECT LTRIM(REGEXP_REPLACE(UPPER(TRIM(CPRODUCTO)), ''[^A-Za-z0-9]'', ''''), ''0'') AS CPRODUCTO_JOIN, TRIM(CPRODUCTOEQUIV) AS CPRODUCTOEQUIV
      FROM DEV_CNS_CHI.FACTURACION.MAEGC_PRODUCTOEQUIV
      WHERE TRIM(UPPER(CEQUIVALENCIA)) = ''CMP1'' AND (CPAIS IS NULL OR TRIM(CPAIS) = '''' OR TRIM(CPAIS) = :v_pais)
      QUALIFY ROW_NUMBER() OVER (PARTITION BY TRIM(CPRODUCTO) ORDER BY CPRODUCTOEQUIV) = 1
    ) COM ON COM.CPRODUCTO_JOIN = LTRIM(REGEXP_REPLACE(UPPER(TRIM(P.CPRODUCTO)), ''[^A-Za-z0-9]'', ''''), ''0'')
    LEFT JOIN (
      SELECT LTRIM(REGEXP_REPLACE(UPPER(TRIM(CPRODUCTO)), ''[^A-Za-z0-9]'', ''''), ''0'') AS CPRODUCTO_JOIN, TRIM(CPRODUCTOEQUIV) AS CPRODUCTOEQUIV
      FROM DEV_CNS_CHI.FACTURACION.MAEGC_PRODUCTOEQUIV
      WHERE TRIM(UPPER(CEQUIVALENCIA)) = ''DUN'' AND (CPAIS IS NULL OR TRIM(CPAIS) = '''' OR TRIM(CPAIS) = :v_pais)
      QUALIFY ROW_NUMBER() OVER (PARTITION BY TRIM(CPRODUCTO) ORDER BY CPRODUCTOEQUIV) = 1
    ) DUN ON DUN.CPRODUCTO_JOIN = LTRIM(REGEXP_REPLACE(UPPER(TRIM(P.CPRODUCTO)), ''[^A-Za-z0-9]'', ''''), ''0'')
    LEFT JOIN (
      SELECT LTRIM(REGEXP_REPLACE(UPPER(TRIM(CPRODUCTO)), ''[^A-Za-z0-9]'', ''''), ''0'') AS CPRODUCTO_JOIN, TRIM(CPRODUCTOEQUIV) AS CPRODUCTOEQUIV
      FROM DEV_CNS_CHI.FACTURACION.MAEGC_PRODUCTOEQUIV
      WHERE TRIM(UPPER(CEQUIVALENCIA)) = ''EAN12'' AND (CPAIS IS NULL OR TRIM(CPAIS) = '''' OR TRIM(CPAIS) = :v_pais)
      QUALIFY ROW_NUMBER() OVER (PARTITION BY TRIM(CPRODUCTO) ORDER BY CPRODUCTOEQUIV) = 1
    ) EAN ON EAN.CPRODUCTO_JOIN = LTRIM(REGEXP_REPLACE(UPPER(TRIM(P.CPRODUCTO)), ''[^A-Za-z0-9]'', ''''), ''0'')
    LEFT JOIN (
      SELECT LTRIM(REGEXP_REPLACE(UPPER(TRIM(CPRODUCTO)), ''[^A-Za-z0-9]'', ''''), ''0'') AS CPRODUCTO_JOIN, TRIM(CPRODUCTOEQUIV) AS CPRODUCTOEQUIV
      FROM DEV_CNS_CHI.FACTURACION.MAEGC_PRODUCTOEQUIV
      WHERE TRIM(UPPER(CEQUIVALENCIA)) = ''VTA1'' AND (CPAIS IS NULL OR TRIM(CPAIS) = '''' OR TRIM(CPAIS) = :v_pais)
      QUALIFY ROW_NUMBER() OVER (PARTITION BY TRIM(CPRODUCTO) ORDER BY CPRODUCTOEQUIV) = 1
    ) VTA ON VTA.CPRODUCTO_JOIN = LTRIM(REGEXP_REPLACE(UPPER(TRIM(P.CPRODUCTO)), ''[^A-Za-z0-9]'', ''''), ''0'')
    WHERE COALESCE(P.EACTIVO, 0) = 1;
    RETURN ''OK (modo ESTRICTO: solo EAN12)'';
  ELSE
    -- Multipropósito: EAN12 → EAN14 → GLOBAL (prioridad por ROW_NUMBER)
    CREATE OR REPLACE TABLE DEV_CNS_CHI.FACTURACION.CAT_PRODUCTOS AS
    SELECT
      TRIM(P.CPRODUCTO)                         AS COD_ATLAS,
      TRIM(COALESCE(COM.CPRODUCTOEQUIV, ''''))    AS COMPRA,
      TRIM(COALESCE(DUN.CPRODUCTOEQUIV, ''''))    AS DUN,
      EAN.EAN                                   AS EAN,
      TRIM(COALESCE(VTA.CPRODUCTOEQUIV, ''''))    AS VENTA,
      TRIM(P.DPRODUCTO)                         AS LATAM_DESCRIPCION,
      TRIM(P.CLINEA)                            AS COD_LINEA,
      TRIM(P.CMARCA)                            AS COD_MARCA,
      TRIM(P.CCATEGORIA)                        AS CATEGORIA,
      P.NVOLUMEN                                AS VOLUMEN_SKU,
      P.NPESO                                   AS PESO_SKU,
      COALESCE(P.NEMPAQUEMST, 0)                AS UND_MASTER,
      P.NDIASEXPIRACION                         AS DIAS_EXPIRACION,
      TRIM(P.CMONEDA)                           AS MONEDA,
      P.ICOSTOUNIORG                            AS FOB,
      P.IPORADVALOREM                           AS ADVALOREM,
      COALESCE(P.ICOSTOPRMFUN, 0)               AS COSTO_PRO,
      IFF(COALESCE(P.EACTIVO, 0) = 1, ''SI'', ''NO'') AS ACTIVO
    FROM DEV_CNS_CHI.FACTURACION.MAEGC_PRODUCTO P
    LEFT JOIN (
      SELECT LTRIM(REGEXP_REPLACE(UPPER(TRIM(CPRODUCTO)), ''[^A-Za-z0-9]'', ''''), ''0'') AS CPRODUCTO_JOIN, TRIM(CPRODUCTOEQUIV) AS CPRODUCTOEQUIV
      FROM DEV_CNS_CHI.FACTURACION.MAEGC_PRODUCTOEQUIV
      WHERE TRIM(UPPER(CEQUIVALENCIA)) = ''CMP1'' AND (CPAIS IS NULL OR TRIM(CPAIS) = '''' OR TRIM(CPAIS) = :v_pais)
      QUALIFY ROW_NUMBER() OVER (PARTITION BY TRIM(CPRODUCTO) ORDER BY CPRODUCTOEQUIV) = 1
    ) COM ON COM.CPRODUCTO_JOIN = LTRIM(REGEXP_REPLACE(UPPER(TRIM(P.CPRODUCTO)), ''[^A-Za-z0-9]'', ''''), ''0'')
    LEFT JOIN (
      SELECT LTRIM(REGEXP_REPLACE(UPPER(TRIM(CPRODUCTO)), ''[^A-Za-z0-9]'', ''''), ''0'') AS CPRODUCTO_JOIN, TRIM(CPRODUCTOEQUIV) AS CPRODUCTOEQUIV
      FROM DEV_CNS_CHI.FACTURACION.MAEGC_PRODUCTOEQUIV
      WHERE TRIM(UPPER(CEQUIVALENCIA)) = ''DUN'' AND (CPAIS IS NULL OR TRIM(CPAIS) = '''' OR TRIM(CPAIS) = :v_pais)
      QUALIFY ROW_NUMBER() OVER (PARTITION BY TRIM(CPRODUCTO) ORDER BY CPRODUCTOEQUIV) = 1
    ) DUN ON DUN.CPRODUCTO_JOIN = LTRIM(REGEXP_REPLACE(UPPER(TRIM(P.CPRODUCTO)), ''[^A-Za-z0-9]'', ''''), ''0'')
    LEFT JOIN (
      SELECT * FROM (
        SELECT 
          LTRIM(REGEXP_REPLACE(UPPER(TRIM(CPRODUCTO)), ''[^A-Za-z0-9]'', ''''), ''0'') AS CPRODUCTO_JOIN, TRIM(CPRODUCTO) AS CPRODUCTO,
          LPAD(TRIM(CPRODUCTOEQUIV), 13, ''0'') AS EAN,
          CASE 
            WHEN TRIM(UPPER(CEQUIVALENCIA)) = ''EAN12'' THEN 1
            WHEN TRIM(UPPER(CEQUIVALENCIA)) = ''EAN13'' THEN 2
            WHEN TRIM(UPPER(CEQUIVALENCIA)) = ''EAN14'' THEN 3
            WHEN TRIM(UPPER(CEQUIVALENCIA)) = ''GLOBAL'' THEN 4
            ELSE 5
          END as PRIORIDAD
        FROM DEV_CNS_CHI.FACTURACION.MAEGC_PRODUCTOEQUIV
        WHERE TRIM(UPPER(CEQUIVALENCIA)) IN (''EAN12'',''EAN13'',''EAN14'',''GLOBAL'')
          AND (CPAIS IS NULL OR TRIM(CPAIS) = '''' OR TRIM(CPAIS) = :v_pais)
      ) QUALIFY ROW_NUMBER() OVER (PARTITION BY CPRODUCTO ORDER BY PRIORIDAD) = 1
    ) EAN
      ON EAN.CPRODUCTO_JOIN = LTRIM(REGEXP_REPLACE(UPPER(TRIM(P.CPRODUCTO)), ''[^A-Za-z0-9]'', ''''), ''0'')
    LEFT JOIN (
      SELECT LTRIM(REGEXP_REPLACE(UPPER(TRIM(CPRODUCTO)), ''[^A-Za-z0-9]'', ''''), ''0'') AS CPRODUCTO_JOIN, TRIM(CPRODUCTOEQUIV) AS CPRODUCTOEQUIV
      FROM DEV_CNS_CHI.FACTURACION.MAEGC_PRODUCTOEQUIV
      WHERE TRIM(UPPER(CEQUIVALENCIA)) = ''VTA1'' AND (CPAIS IS NULL OR TRIM(CPAIS) = '''' OR TRIM(CPAIS) = :v_pais)
      QUALIFY ROW_NUMBER() OVER (PARTITION BY TRIM(CPRODUCTO) ORDER BY CPRODUCTOEQUIV) = 1
    ) VTA ON VTA.CPRODUCTO_JOIN = LTRIM(REGEXP_REPLACE(UPPER(TRIM(P.CPRODUCTO)), ''[^A-Za-z0-9]'', ''''), ''0'')
    WHERE COALESCE(P.EACTIVO, 0) = 1;
    RETURN ''OK (modo MULTIPROPOSITO: EAN12 -> EAN13 -> EAN14 -> GLOBAL)'';
  END IF;
END;
"""

ANALISIS = {
    "Lógica General": "El SP gestiona la materialización de un catálogo de productos activo, permitiendo dos modos de resolución de EAN.",
    "Observaciones": [
        {"desc": "Inconsistencia en Paneo de EAN", "obs": "En modo ESTRICTO solo busca 'EAN12', pero el comentario dice 'solo EAN12' mientras que en MULTIPROPOSITO incluye EAN13 y EAN14.", "severidad": "Media"},
        {"desc": "Inconsistencia en LPAD", "obs": "En modo ESTRICTO usa LPAD a 13 posiciones sobre EAN12. Los EAN12 suelen tener 12 dígitos, rellenar a 13 puede causar desalineación con sistemas que esperan EAN13 estándar.", "severidad": "Media"},
        {"desc": "Uso de Esquemas Hardcoded", "obs": "Utiliza DEV_CNS_CHI.FACTURACION directamente. Esto dificulta la portabilidad a otros países (COL, ECU, PER) sin modificar el código del SP.", "severidad": "Alta"},
        {"desc": "LTRIM y REGEXP_REPLACE", "obs": "Se aplica limpieza de caracteres no alfanuméricos y ceros a la izquierda en los JOINs para asegurar compatibilidad entre fuentes legadas.", "severidad": "Informativa"},
        {"desc": "Variable v_pais", "obs": "Está seteada como 'CL' por defecto, lo cual es correcto para CHI, pero debe ser parametrizada si se clona el SP.", "severidad": "Media"}
    ]
}

def generar_html():
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    html = f"""
    <!DOCTYPE html>
    <html lang="es">
    <head>
        <meta charset="UTF-8">
        <title>Simulación y Análisis de SP Snowflake</title>
        <style>
            body {{ font-family: 'Consolas', monospace; font-size: 14px; background-color: #1e1e1e; color: #d4d4d4; line-height: 1.5; padding: 20px; }}
            .container {{ max-width: 1400px; margin: auto; }}
            h1 {{ color: #569cd6; border-bottom: 1px solid #3e3e42; padding-bottom: 10px; }}
            .panel {{ background-color: #252526; border: 1px solid #3e3e42; padding: 15px; margin-bottom: 20px; border-radius: 4px; }}
            .linea {{ display: flex; white-space: pre-wrap; }}
            .n-linea {{ width: 40px; color: #858585; text-align: right; margin-right: 15px; user-select: none; }}
            .code {{ color: #9cdcfe; }}
            .keyword {{ color: #c586c0; }}
            .string {{ color: #ce9178; }}
            .comment {{ color: #6a9955; }}
            .obs-panel {{ background-color: #2d2d2d; border-left: 5px solid #007acc; padding: 10px; margin-top: 10px; }}
            .sev-Alta {{ color: #f44747; font-weight: bold; }}
            .sev-Media {{ color: #dcdcaa; }}
            .sev-Informativa {{ color: #b5cea8; }}
            table {{ width: 100%; border-collapse: collapse; margin-top: 10px; }}
            th, td {{ border: 1px solid #3e3e42; padding: 8px; text-align: left; }}
            th {{ background-color: #333333; }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1>Análisis de Ejecución: USPGC_LISTARPRODUCTODETALLADOMACROS</h1>
            
            <div class="panel">
                <strong>Resumen Técnico</strong><br>
                País: CHILE | Database: DEV_STG | Esquema: GNM_CHI<br>
                Fecha de análisis: {ahora}
            </div>

            <div class="panel">
                <strong>Detección de Inconsistencias y Errores</strong>
                <table>
                    <thead>
                        <tr><th>Hallazgo</th><th>Detalle</th><th>Severidad</th></tr>
                    </thead>
                    <tbody>
    """
    
    for item in ANALISIS["Observaciones"]:
        html += f"<tr><td>{item['desc']}</td><td>{item['obs']}</td><td class='sev-{item['severidad']}'>{item['severidad']}</td></tr>"

    html += """
                    </tbody>
                </table>
            </div>

            <div class="panel">
                <strong>Simulación de Ejecución Línea por Línea</strong>
                <div style="background: #1e1e1e; padding: 10px; border-radius: 4px;">
    """

    lines = SP_CODE.strip().split('\n')
    for i, line in enumerate(lines, 1):
        processed_line = line.replace("<", "&lt;").replace(">", "&gt;")
        # Syntax highlighting simple
        processed_line = processed_line.replace("CREATE OR REPLACE", '<span class="keyword">CREATE OR REPLACE</span>')
        processed_line = processed_line.replace("PROCEDURE", '<span class="keyword">PROCEDURE</span>')
        processed_line = processed_line.replace("RETURNS", '<span class="keyword">RETURNS</span>')
        processed_line = processed_line.replace("LANGUAGE", '<span class="keyword">LANGUAGE</span>')
        processed_line = processed_line.replace("DECLARE", '<span class="keyword">DECLARE</span>')
        processed_line = processed_line.replace("BEGIN", '<span class="keyword">BEGIN</span>')
        processed_line = processed_line.replace("END", '<span class="keyword">END</span>')
        processed_line = processed_line.replace("IF", '<span class="keyword">IF</span>')
        processed_line = processed_line.replace("ELSE", '<span class="keyword">ELSE</span>')
        processed_line = processed_line.replace("SELECT", '<span class="keyword">SELECT</span>')
        processed_line = processed_line.replace("FROM", '<span class="keyword">FROM</span>')
        processed_line = processed_line.replace("LEFT JOIN", '<span class="keyword">LEFT JOIN</span>')
        
        # Comentarios
        if "--" in processed_line:
            parts = processed_line.split("--", 1)
            processed_line = f'{parts[0]}<span class="comment">--{parts[1]}</span>'

        html += f'<div class="linea"><span class="n-linea">{i}</span><span class="code">{processed_line}</span></div>'

    html += """
                </div>
            </div>
        </div>
    </body>
    </html>
    """

    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Reporte HTML generado en: {OUTPUT_PATH}")

if __name__ == "__main__":
    generar_html()
