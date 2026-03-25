
import os, snowflake.connector
from dotenv import load_dotenv

load_dotenv()

def deploy():
    try:
        ctx = snowflake.connector.connect(
            user=os.getenv('SNOWFLAKE_USER'),
            password=os.getenv('SNOWFLAKE_PASSWORD'),
            account=os.getenv('SNOWFLAKE_ACCOUNT'),
            warehouse=os.getenv('SNOWFLAKE_WAREHOUSE', 'COMPUTE_WH'),
            role=os.getenv('SNOWFLAKE_ROLE', 'SYSADMIN')
        )
        cs = ctx.cursor()
        
        sql = """
CREATE OR REPLACE PROCEDURE DEV_STG.GNM_COL.USPGC_RPTREPORTEUNICODEVENTASMACROS(FDESDE DATE, FHASTA DATE)
RETURNS VARCHAR
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
  DECLARE
    v_rows NUMBER(38,0) DEFAULT 0;
  BEGIN
    -- 1. Crear tabla final en el esquema de consumo para Colombia
    CREATE OR REPLACE TABLE DEV_CNS_COL.FACTURACION.FACTURACION AS
    WITH
    CAB AS (
      SELECT * FROM (
        SELECT
          TRIM(COALESCE(CDOCUMENTOVTACAB, ''))   AS CDOCUMENTOVTACAB,
          TRIM(UPPER(COALESCE(CTIPODOCUMENTO, ''))) AS CTIPODOCUMENTO,
          CASE 
             WHEN FEMISION IS NULL THEN NULL
             ELSE TRY_TO_DATE(LEFT(TO_VARCHAR(FEMISION), 10))
          END AS FECHA_EMISION,
          TRIM(UPPER(COALESCE(EDOCUMENTOVTACAB, ''))) AS ESTADO_COD,
          TRIM(CSERIE)                            AS SERIE,
          TRIM(CCORRELATIVO)                      AS CCORRELATIVO,
          TRIM(CCLIENTE)                          AS COD_CLIENTE,
          TRIM(DRAZONSOCIAL)                      AS NOMBRE_CLIENTE,
          COALESCE(EREBATE, 0)                    AS EREBATE,
          CCONCEPTO                               AS CONCEPTO_COD
        FROM DEV_CNS_COL.FACTURACION.MOVGC_VTDOCUMENTOVTACAB
        WHERE 
          -- Colombia usa 'OV' como tipo principal de venta según diagnóstico
          TRIM(UPPER(COALESCE(CTIPODOCUMENTO, ''))) IN ('FT','FE','FV','DV','NC','OV')
          AND CDOCUMENTOVTACAB IS NOT NULL
          AND TRIM(UPPER(COALESCE(EDOCUMENTOVTACAB, ''))) <> 'NVO'
      )
      WHERE FECHA_EMISION BETWEEN :FDESDE AND :FHASTA
    ),
    DET AS (
      SELECT
        TRIM(CDOCUMENTOVTACAB)                  AS CDOCUMENTOVTACAB,
        TRIM(CPRODUCTO)                         AS COD_PRODUCTO,
        TRIM(DPRODUCTO)                         AS DESC_PRODUCTO,
        COALESCE(NUNIDADES, 0)                  AS UNIDADES,
        COALESCE(ISUBTOTAJUORG, 0)              AS SUBTOTAL_UNITARIO_AJU_ORG
      FROM DEV_CNS_COL.FACTURACION.MOVGC_VTDOCUMENTOVTADET
      WHERE CDOCUMENTOVTACAB IS NOT NULL
    )
    SELECT
      IFF(CAB.EREBATE = 1, 'SI', 'NO') AS REBATE,
      CAB.ESTADO_COD,
      CAB.CTIPODOCUMENTO AS TIPO_COD,
      CAB.SERIE,
      CAB.CCORRELATIVO AS CORRELATIVO,
      CAB.CDOCUMENTOVTACAB AS DOCUMENTO,
      CAB.FECHA_EMISION,
      CAB.COD_CLIENTE,
      CAB.NOMBRE_CLIENTE,
      CAB.CONCEPTO_COD,
      DET.COD_PRODUCTO,
      DET.DESC_PRODUCTO,
      DET.UNIDADES,
      DET.SUBTOTAL_UNITARIO_AJU_ORG
    FROM CAB
    INNER JOIN DET ON CAB.CDOCUMENTOVTACAB = DET.CDOCUMENTOVTACAB;

    SELECT COUNT(*) INTO :v_rows FROM DEV_CNS_COL.FACTURACION.FACTURACION;
    RETURN 'OK. Filas creadas: ' || :v_rows;
  END;
$$
;
"""
        cs.execute(sql)
        print("SP Reparado para Colombia.")

        # Test
        test_call = "CALL DEV_STG.GNM_COL.USPGC_RPTREPORTEUNICODEVENTASMACROS('2022-01-01', '2022-12-31')"
        print(f"Ejecutando test: {test_call}")
        cs.execute(test_call)
        print(f"Resultado: {cs.fetchone()[0]}")

        cs.close(); ctx.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    deploy()
