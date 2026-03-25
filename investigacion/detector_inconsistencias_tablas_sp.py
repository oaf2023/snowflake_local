# ============================================================================
# Archivo         : investigacion/detector_inconsistencias_tablas_sp.py
# Descripción     : Detecta inconsistencias entre las tablas declaradas como 
#                   requeridas y el uso real dentro de un Stored Procedure específico.
#                   Genera un reporte HTML con los hallazgos.
# Autor           : GitHub Copilot
# Fecha           : 2026-03-19
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Uso             : python investigacion/detector_inconsistencias_tablas_sp.py
# ============================================================================

from __future__ import annotations

import os
import re
from pathlib import Path
from datetime import datetime
from decimal import Decimal, getcontext

# Configuración decimal (AGENTS.MD §5)
getcontext().prec = 28

OUTPUT_PATH = Path("C:/Ciencia de Datos/SnowFlake_local/investigacion/rpt_inconsistencias_tablas_sp.html")

# Datos de entrada
TABLAS_DECLARADAS = ["MAEGC_PRODUCTO", "MAEGC_PRODUCTOEQUIV", "MAEGC_LINEA", "MAEGC_MARCA"]

SP_CODE = """
CREATE OR REPLACE PROCEDURE DEV_STG.GNM_CHI.USPGC_LISTARPRODUCTODETALLADOMACROS("EAN_MODE" VARCHAR DEFAULT 'MULTIPROPOSITO')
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

def analizar_inconsistencias():
    # Detectar tablas usadas en el SP
    tablas_usadas = set()
    matches = re.findall(r"(?:FROM|JOIN)\s+(?:[\w.]+\.)?(\w+)", SP_CODE, re.IGNORECASE)
    for m in matches:
        tablas_usadas.add(m.upper())
    
    # Análisis cruzado
    sobrantes = [t for t in TABLAS_DECLARADAS if t not in tablas_usadas]
    faltantes = [t for t in tablas_usadas if t not in TABLAS_DECLARADAS]
    
    # Hallazgos específicos
    hallazgos = []
    if "MAEGC_LINEA" in sobrantes:
        hallazgos.append({
            "tipo": "Sobrante",
            "item": "MAEGC_LINEA",
            "motivo": "Declarada en reporte pero NO está en el FROM/JOIN del SP. Se limpia el campo 'CLINEA' de P, pero no se hace JOIN a la maestra.",
            "critico": False
        })
    if "MAEGC_MARCA" in sobrantes:
        hallazgos.append({
            "tipo": "Sobrante",
            "item": "MAEGC_MARCA",
            "motivo": "Declarada en reporte pero NO está en el FROM/JOIN del SP. Se usa 'CMARCA' de la tabla de productos directamente.",
            "critico": False
        })
        
    # Inconsistencia de Datos Lógica
    if "MAEGC_PRODUCTO" in tablas_usadas:
        hallazgos.append({
            "tipo": "Lógica",
            "item": "JOIN MAEGC_PRODUCTO",
            "motivo": "El SP usa la tabla MAEGC_PRODUCTO pero en el SELECT solo captura el código de Línea y Marca como strings. Si el reporte requiere descripciones de la maestra, faltan los JOINs correspondientes.",
            "critico": True
        })

    return tablas_usadas, sobrantes, faltantes, hallazgos

def generar_html(tablas_usadas, sobrantes, faltantes, hallazgos):
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    html = f"""
    <!DOCTYPE html>
    <html lang="es">
    <head>
        <meta charset="UTF-8">
        <style>
            body {{ font-family: 'Segoe UI', sans-serif; background: #f0f2f5; padding: 30px; }}
            .card {{ background: white; padding: 25px; border-radius: 12px; box-shadow: 0 4px 15px rgba(0,0,0,0.1); max-width: 1000px; margin: auto; }}
            h1 {{ color: #1a73e8; border-bottom: 3px solid #1a73e8; padding-bottom: 10px; }}
            .badge {{ padding: 5px 12px; border-radius: 20px; font-size: 12px; font-weight: bold; }}
            .badge-sobrante {{ background: #feefc3; color: #b06000; }}
            .badge-critico {{ background: #fce8e6; color: #d93025; }}
            .badge-ok {{ background: #e6f4ea; color: #137333; }}
            table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
            th, td {{ padding: 12px; border: 1px solid #dadce0; text-align: left; }}
            th {{ background: #f8f9fa; }}
            .code-box {{ background: #202124; color: #e8eaed; padding: 15px; border-radius: 8px; font-family: monospace; overflow-x: auto; }}
        </style>
    </head>
    <body>
        <div class="card">
            <h1>Inconsistencias: Tablas vs Stored Procedure</h1>
            <p><strong>Fecha:</strong> {ahora}</p>
            
            <h3>1. Comparación de Inventario</h3>
            <table>
                <tr><th>Categoría</th><th>Detalle</th></tr>
                <tr><td>Tablas Declaradas (reportes_config.json)</td><td>{", ".join(TABLAS_DECLARADAS)}</td></tr>
                <tr><td>Tablas Usadas Realmente en el SP</td><td>{", ".join(tablas_usadas)}</td></tr>
                <tr style="background: #fff3e0;"><td><strong>Tablas Declaradas NO Usadas (Limpiar)</strong></td><td>{", ".join(sobrantes) or "Ninguna"}</td></tr>
            </table>

            <h3>2. Hallazgos Detallados</h3>
            <table>
                <thead>
                    <tr><th>Tipo</th><th>Item</th><th>Descripción del Problema</th></tr>
                </thead>
                <tbody>
    """
    
    for h in hallazgos:
        badge = "badge-critico" if h.get("critico") else "badge-sobrante"
        html += f"""
            <tr>
                <td><span class="badge {badge}">{h['tipo']}</span></td>
                <td>{h['item']}</td>
                <td>{h['motivo']}</td>
            </tr>
        """
        
    html += """
                </tbody>
            </table>

            <h3>3. Resumen de Acción Recomendada</h3>
            <div style="background: #e8f0fe; padding: 15px; border-radius: 8px; border-left: 5px solid #1967d2;">
                <ul>
                    <li><strong>Remover:</strong> MAEGC_LINEA y MAEGC_MARCA de la configuración de requerimientos si no se planea expandir el SP.</li>
                    <li><strong>Corregir:</strong> Si el reporte necesita el nombre de la marca/línea, el SP tiene una inconsistencia lógica al no incluirlas en el catálogo físico generado.</li>
                    <li><strong>Validación de EAN:</strong> El SP genera EAN basándose en prioridades, pero la configuración no especifica qué tipo de EAN espera el consumidor final.</li>
                </ul>
            </div>
        </div>
    </body>
    </html>
    """

    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Reporte de inconsistencias generado en: {OUTPUT_PATH}")

if __name__ == "__main__":
    t_usad, t_sob, t_falt, hall = analizar_inconsistencias()
    generar_html(t_usad, t_sob, t_falt, hall)
