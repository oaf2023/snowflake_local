/* ============================================================================
 * Archivo         : investigacion/query_catalogo_sin_linea_marca.sql
 * Descripción     : Query de Snowflake para completar el catálogo de productos
 *                   sin depender de las tablas MAEGC_LINEA y MAEGC_MARCA.
 *                   Asegura que todos los productos en MAEGC_PRODUCTO mantengan
 *                   sus datos de EAN si existen en MAEGC_PRODUCTOEQUIV.
 * Autor           : GitHub Copilot
 * Fecha           : 2026-03-19
 * Versión         : 1.0.0
 * Lenguaje        : Snowflake SQL
 * Uso             : Ejecutar directamente en la consola de Snowflake (adaptar DB/Schema)
 * ============================================================================ */

-- Nota: Se crea la tabla CAT_PRODUCTOS_SIN omitiendo JOINS con LINEA y MARCA
-- para evitar la pérdida de registros activos que no tengan integridad referencial en esas tablas.

CREATE OR REPLACE TABLE DEV_CNS_CHI.FACTURACION.CAT_PRODUCTOS_SIN AS
WITH EAN_PRIORIZADO AS (
    SELECT 
        LTRIM(REGEXP_REPLACE(UPPER(TRIM(CPRODUCTO)), '[^A-Za-z0-0-9]', ''), '0') AS CPRODUCTO_JOIN,
        LPAD(TRIM(CPRODUCTOEQUIV), 13, '0') AS EAN,
        CASE 
            WHEN TRIM(UPPER(CEQUIVALENCIA)) = 'EAN12' THEN 1
            WHEN TRIM(UPPER(CEQUIVALENCIA)) = 'EAN13' THEN 2
            WHEN TRIM(UPPER(CEQUIVALENCIA)) = 'EAN14' THEN 3
            WHEN TRIM(UPPER(CEQUIVALENCIA)) = 'GLOBAL' THEN 4
            ELSE 5 
        END AS PRIORIDAD
    FROM DEV_CNS_CHI.FACTURACION.MAEGC_PRODUCTOEQUIV
    WHERE TRIM(UPPER(CEQUIVALENCIA)) IN ('EAN12', 'EAN13', 'EAN14', 'GLOBAL')
      AND (CPAIS IS NULL OR TRIM(CPAIS) = '' OR TRIM(CPAIS) = 'CL')
    QUALIFY ROW_NUMBER() OVER (PARTITION BY CPRODUCTO_JOIN ORDER BY PRIORIDAD ASC, CPRODUCTOEQUIV ASC) = 1
),
EQUIV_CMP AS (
    SELECT 
        LTRIM(REGEXP_REPLACE(UPPER(TRIM(CPRODUCTO)), '[^A-Za-z0-0-9]', ''), '0') AS CPRODUCTO_JOIN,
        TRIM(CPRODUCTOEQUIV) AS CPRODUCTOEQUIV
    FROM DEV_CNS_CHI.FACTURACION.MAEGC_PRODUCTOEQUIV
    WHERE TRIM(UPPER(CEQUIVALENCIA)) = 'CMP1' AND (CPAIS IS NULL OR TRIM(CPAIS) = '' OR TRIM(CPAIS) = 'CL')
    QUALIFY ROW_NUMBER() OVER (PARTITION BY CPRODUCTO_JOIN ORDER BY CPRODUCTOEQUIV) = 1
),
EQUIV_DUN AS (
    SELECT 
        LTRIM(REGEXP_REPLACE(UPPER(TRIM(CPRODUCTO)), '[^A-Za-z0-0-9]', ''), '0') AS CPRODUCTO_JOIN,
        TRIM(CPRODUCTOEQUIV) AS CPRODUCTOEQUIV
    FROM DEV_CNS_CHI.FACTURACION.MAEGC_PRODUCTOEQUIV
    WHERE TRIM(UPPER(CEQUIVALENCIA)) = 'DUN' AND (CPAIS IS NULL OR TRIM(CPAIS) = '' OR TRIM(CPAIS) = 'CL')
    QUALIFY ROW_NUMBER() OVER (PARTITION BY CPRODUCTO_JOIN ORDER BY CPRODUCTOEQUIV) = 1
),
EQUIV_VTA AS (
    SELECT 
        LTRIM(REGEXP_REPLACE(UPPER(TRIM(CPRODUCTO)), '[^A-Za-z0-0-9]', ''), '0') AS CPRODUCTO_JOIN,
        TRIM(CPRODUCTOEQUIV) AS CPRODUCTOEQUIV
    FROM DEV_CNS_CHI.FACTURACION.MAEGC_PRODUCTOEQUIV
    WHERE TRIM(UPPER(CEQUIVALENCIA)) = 'VTA1' AND (CPAIS IS NULL OR TRIM(CPAIS) = '' OR TRIM(CPAIS) = 'CL')
    QUALIFY ROW_NUMBER() OVER (PARTITION BY CPRODUCTO_JOIN ORDER BY CPRODUCTOEQUIV) = 1
)
SELECT
    TRIM(P.CPRODUCTO)                         AS COD_ATLAS,
    TRIM(COALESCE(COM.CPRODUCTOEQUIV, ''))    AS COMPRA,
    TRIM(COALESCE(DUN.CPRODUCTOEQUIV, ''))    AS DUN,
    COALESCE(EAN.EAN, '')                     AS EAN,
    TRIM(COALESCE(VTA.CPRODUCTOEQUIV, ''))    AS VENTA,
    TRIM(P.DPRODUCTO)                         AS LATAM_DESCRIPCION,
    TRIM(P.CLINEA)                            AS COD_LINEA,  -- Se mantiene el código, pero no se valida contra MAEGC_LINEA
    TRIM(P.CMARCA)                            AS COD_MARCA,  -- Se mantiene el código, pero no se valida contra MAEGC_MARCA
    TRIM(P.CCATEGORIA)                        AS CATEGORIA,
    P.NVOLUMEN                                AS VOLUMEN_SKU,
    P.NPESO                                   AS PESO_SKU,
    COALESCE(P.NEMPAQUEMST, 0)                AS UND_MASTER,
    P.NDIASEXPIRACION                         AS DIAS_EXPIRACION,
    TRIM(P.CMONEDA)                           AS MONEDA,
    P.ICOSTOUNIORG                            AS FOB,
    P.IPORADVALOREM                           AS ADVALOREM,
    COALESCE(P.ICOSTOPRMFUN, 0)               AS COSTO_PRO,
    IFF(COALESCE(P.EACTIVO, 0) = 1, 'SI', 'NO') AS ACTIVO
FROM DEV_CNS_CHI.FACTURACION.MAEGC_PRODUCTO P
LEFT JOIN EQUIV_CMP COM ON COM.CPRODUCTO_JOIN = LTRIM(REGEXP_REPLACE(UPPER(TRIM(P.CPRODUCTO)), '[^A-Za-z0-0-9]', ''), '0')
LEFT JOIN EQUIV_DUN DUN ON DUN.CPRODUCTO_JOIN = LTRIM(REGEXP_REPLACE(UPPER(TRIM(P.CPRODUCTO)), '[^A-Za-z0-0-9]', ''), '0')
LEFT JOIN EAN_PRIORIZADO EAN ON EAN.CPRODUCTO_JOIN = LTRIM(REGEXP_REPLACE(UPPER(TRIM(P.CPRODUCTO)), '[^A-Za-z0-0-9]', ''), '0')
LEFT JOIN EQUIV_VTA VTA ON VTA.CPRODUCTO_JOIN = LTRIM(REGEXP_REPLACE(UPPER(TRIM(P.CPRODUCTO)), '[^A-Za-z0-0-9]', ''), '0')
WHERE COALESCE(P.EACTIVO, 0) = 1;
