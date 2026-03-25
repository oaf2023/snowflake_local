-- ============================================================================
-- SQL de Automatización: Snowflake Data Factory
-- Propósito: Automatizar la carga de CNS mediante Streams y Tasks.
-- ============================================================================

-- 1. Crear STREAMS para detectar cambios en LND
-- Gobernanza: Streams/Tasks/Procedures viven en STG: DEV_STG.GNM_{PAIS}
-- Nota: Hacerlo por cada tabla crítica (ej: MOVGC_VTDOCUMENTOVTACAB)
CREATE OR REPLACE STREAM DEV_STG.GNM_CHI.STR_MOVGC_VTDOCUMENTOVTACAB
ON TABLE DEV_LND._ERP_CHI.MOVGC_VTDOCUMENTOVTACAB;

-- 2. Crear TASK para procesar los cambios automáticamente
-- Esta tarea se ejecuta solo si el stream tiene datos.
CREATE OR REPLACE TASK DEV_STG.GNM_CHI.TSK_PROCESAR_VENTAS_CNS
WAREHOUSE = 'GENOMMA'
SCHEDULE = 'USING CRON 0 2 * * * America/Santiago' -- Todos los días a las 2 AM
WHEN SYSTEM$STREAM_HAS_DATA('DEV_STG.GNM_CHI.STR_MOVGC_VTDOCUMENTOVTACAB')
AS
-- Aquí se invocaría el procedimiento almacenado que ejecuta la lógica de ETLAgent
-- Gobernanza: SPs en DEV_STG.GNM_CHI; tablas finales en DEV_CNS_CHI.FACTURACION
CALL DEV_STG.GNM_CHI.USPGC_RPTREPORTEUNICODEVENTASMACROS();

-- 3. Habilitar la Tarea
ALTER TASK DEV_STG.GNM_CHI.TSK_PROCESAR_VENTAS_CNS RESUME;

-- ============================================================================
-- RECOMENDACIÓN DE DISEÑO (Cuaderno Snowflake)
-- ============================================================================
-- Usar "Server-side Processing" siempre que sea posible. 
-- Si la lógica de ETLAgent es compleja, envolverla en un Python Stored Procedure
-- usando Snowpark para aprovechar el cómputo de Snowflake.
