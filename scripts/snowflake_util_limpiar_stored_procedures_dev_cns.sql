/* ============================================================================
 * Archivo         : snowflake_util_limpiar_stored_procedures_dev_cns.sql
 * Descripción     : Stored Procedure utilitario para borrar TODOS los Stored
 *                   Procedures existentes en DEV_CNS_{PAIS}.FACTURACION y dejar
 *                   el esquema limpio (con soporte dry-run).
 * Autor           : Oscar Fontana
 * Fecha           : 2026-02-27
 * Versión         : 1.0.0
 * Lenguaje        : Snowflake SQL (Snowflake Scripting)
 * Uso             : 1) Ejecutar este script (deploy una vez)
 *                   2) Preview (no borra):
 *                      CALL DEV_CNS_CHI.FACTURACION.USP_UTIL_BORRAR_PROCS_CNS(TRUE);
 *                   3) Ejecución real (borra):
 *                      CALL DEV_CNS_CHI.FACTURACION.USP_UTIL_BORRAR_PROCS_CNS(FALSE);
 * ============================================================================ */

/* ============================================================================
 * NOTA
 * - Este utilitario borra PROCEDURES dentro del schema indicado.
 * - Se excluye a sí mismo (USP_UTIL_BORRAR_PROCS_CNS) para evitar auto-borrado.
 * - Si existen procedimientos con overloads, se borra cada firma encontrada.
 * - Requiere permisos/ownership para ejecutar DROP PROCEDURE.
 * ============================================================================ */

/* ============================================================================
 * Sección         : UTIL — CHILE (DEV_CNS_CHI.FACTURACION)
 * ============================================================================ */

CREATE OR REPLACE PROCEDURE DEV_CNS_CHI.FACTURACION.USP_UTIL_BORRAR_PROCS_CNS(DRY_RUN BOOLEAN DEFAULT TRUE)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
  v_db STRING DEFAULT 'DEV_CNS_CHI';
  v_schema STRING DEFAULT 'FACTURACION';
  v_dry_run BOOLEAN DEFAULT DRY_RUN;

  v_stmt STRING;
  v_dropped ARRAY DEFAULT ARRAY_CONSTRUCT();
  v_errors ARRAY DEFAULT ARRAY_CONSTRUCT();

  v_args_raw STRING;
  v_inner STRING;
  v_part STRING;
  v_level NUMBER DEFAULT 0;
  v_i NUMBER DEFAULT 1;
  v_ch STRING;
  v_parts ARRAY;
  v_types ARRAY;
  v_type STRING;
  v_pos NUMBER;
  v_signature STRING;
BEGIN
  EXECUTE IMMEDIATE 'SHOW PROCEDURES IN SCHEMA ' || v_db || '.' || v_schema;

  LET rs RESULTSET := (
    SELECT
      NAME::STRING      AS PROC_NAME,
      ARGUMENTS::STRING AS PROC_ARGS
    FROM TABLE(RESULT_SCAN(LAST_QUERY_ID()))
  );

  FOR rec IN rs DO
    IF (UPPER(rec.PROC_NAME) = 'USP_UTIL_BORRAR_PROCS_CNS') THEN
      CONTINUE;
    END IF;

    v_args_raw := COALESCE(rec.PROC_ARGS, '()');

    IF (TRIM(v_args_raw) = '()') THEN
      v_signature := '()';
    ELSE
      v_inner := SUBSTR(v_args_raw, 2, LENGTH(v_args_raw) - 2);

      v_parts := ARRAY_CONSTRUCT();
      v_part := '';
      v_level := 0;
      v_i := 1;
      WHILE (v_i <= LENGTH(v_inner)) DO
        v_ch := SUBSTR(v_inner, v_i, 1);

        IF (v_ch = '(') THEN
          v_level := v_level + 1;
        END IF;
        IF (v_ch = ')') THEN
          v_level := v_level - 1;
        END IF;

        IF (v_ch = ',' AND v_level = 0) THEN
          v_parts := ARRAY_APPEND(v_parts, TRIM(v_part));
          v_part := '';
        ELSE
          v_part := v_part || v_ch;
        END IF;

        v_i := v_i + 1;
      END WHILE;

      IF (TRIM(v_part) <> '') THEN
        v_parts := ARRAY_APPEND(v_parts, TRIM(v_part));
      END IF;

      v_types := ARRAY_CONSTRUCT();
      IF (ARRAY_SIZE(v_parts) > 0) THEN
        FOR j IN 0..(ARRAY_SIZE(v_parts) - 1) DO
          v_part := COALESCE(v_parts[j]::STRING, '');
          v_pos := POSITION(' ' IN v_part);
          IF (v_pos > 0) THEN
            v_type := LTRIM(SUBSTR(v_part, v_pos + 1));
          ELSE
            v_type := TRIM(v_part);
          END IF;
          v_types := ARRAY_APPEND(v_types, v_type);
        END FOR;
      END IF;

      v_signature := '(' || ARRAY_TO_STRING(v_types, ', ') || ')';
    END IF;

    v_stmt := 'DROP PROCEDURE IF EXISTS ' || v_db || '.' || v_schema || '.' || rec.PROC_NAME || v_signature;

    IF (v_dry_run) THEN
      v_dropped := ARRAY_APPEND(v_dropped, OBJECT_CONSTRUCT('dry_run', TRUE, 'sql', v_stmt));
    ELSE
      BEGIN
        EXECUTE IMMEDIATE v_stmt;
        v_dropped := ARRAY_APPEND(v_dropped, OBJECT_CONSTRUCT('dry_run', FALSE, 'sql', v_stmt));
      EXCEPTION
        WHEN OTHER THEN
          v_errors := ARRAY_APPEND(v_errors, OBJECT_CONSTRUCT('sql', v_stmt, 'error', SQLERRM));
      END;
    END IF;
  END FOR;

  RETURN OBJECT_CONSTRUCT(
    'ok', (ARRAY_SIZE(v_errors) = 0),
    'target', v_db || '.' || v_schema,
    'dry_run', v_dry_run,
    'dropped_count', ARRAY_SIZE(v_dropped),
    'errors_count', ARRAY_SIZE(v_errors),
    'dropped', v_dropped,
    'errors', v_errors
  );
END;
$$;

/* ============================================================================
 * Sección         : UTIL — COLOMBIA (DEV_CNS_COL.FACTURACION)
 * ============================================================================ */

CREATE OR REPLACE PROCEDURE DEV_CNS_COL.FACTURACION.USP_UTIL_BORRAR_PROCS_CNS(DRY_RUN BOOLEAN DEFAULT TRUE)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
  v_db STRING DEFAULT 'DEV_CNS_COL';
  v_schema STRING DEFAULT 'FACTURACION';
  v_dry_run BOOLEAN DEFAULT DRY_RUN;

  v_stmt STRING;
  v_dropped ARRAY DEFAULT ARRAY_CONSTRUCT();
  v_errors ARRAY DEFAULT ARRAY_CONSTRUCT();

  v_args_raw STRING;
  v_inner STRING;
  v_part STRING;
  v_level NUMBER DEFAULT 0;
  v_i NUMBER DEFAULT 1;
  v_ch STRING;
  v_parts ARRAY;
  v_types ARRAY;
  v_type STRING;
  v_pos NUMBER;
  v_signature STRING;
BEGIN
  EXECUTE IMMEDIATE 'SHOW PROCEDURES IN SCHEMA ' || v_db || '.' || v_schema;

  LET rs RESULTSET := (
    SELECT
      NAME::STRING      AS PROC_NAME,
      ARGUMENTS::STRING AS PROC_ARGS
    FROM TABLE(RESULT_SCAN(LAST_QUERY_ID()))
  );

  FOR rec IN rs DO
    IF (UPPER(rec.PROC_NAME) = 'USP_UTIL_BORRAR_PROCS_CNS') THEN
      CONTINUE;
    END IF;

    v_args_raw := COALESCE(rec.PROC_ARGS, '()');

    IF (TRIM(v_args_raw) = '()') THEN
      v_signature := '()';
    ELSE
      v_inner := SUBSTR(v_args_raw, 2, LENGTH(v_args_raw) - 2);

      v_parts := ARRAY_CONSTRUCT();
      v_part := '';
      v_level := 0;
      v_i := 1;
      WHILE (v_i <= LENGTH(v_inner)) DO
        v_ch := SUBSTR(v_inner, v_i, 1);

        IF (v_ch = '(') THEN
          v_level := v_level + 1;
        END IF;
        IF (v_ch = ')') THEN
          v_level := v_level - 1;
        END IF;

        IF (v_ch = ',' AND v_level = 0) THEN
          v_parts := ARRAY_APPEND(v_parts, TRIM(v_part));
          v_part := '';
        ELSE
          v_part := v_part || v_ch;
        END IF;

        v_i := v_i + 1;
      END WHILE;

      IF (TRIM(v_part) <> '') THEN
        v_parts := ARRAY_APPEND(v_parts, TRIM(v_part));
      END IF;

      v_types := ARRAY_CONSTRUCT();
      IF (ARRAY_SIZE(v_parts) > 0) THEN
        FOR j IN 0..(ARRAY_SIZE(v_parts) - 1) DO
          v_part := COALESCE(v_parts[j]::STRING, '');
          v_pos := POSITION(' ' IN v_part);
          IF (v_pos > 0) THEN
            v_type := LTRIM(SUBSTR(v_part, v_pos + 1));
          ELSE
            v_type := TRIM(v_part);
          END IF;
          v_types := ARRAY_APPEND(v_types, v_type);
        END FOR;
      END IF;

      v_signature := '(' || ARRAY_TO_STRING(v_types, ', ') || ')';
    END IF;

    v_stmt := 'DROP PROCEDURE IF EXISTS ' || v_db || '.' || v_schema || '.' || rec.PROC_NAME || v_signature;

    IF (v_dry_run) THEN
      v_dropped := ARRAY_APPEND(v_dropped, OBJECT_CONSTRUCT('dry_run', TRUE, 'sql', v_stmt));
    ELSE
      BEGIN
        EXECUTE IMMEDIATE v_stmt;
        v_dropped := ARRAY_APPEND(v_dropped, OBJECT_CONSTRUCT('dry_run', FALSE, 'sql', v_stmt));
      EXCEPTION
        WHEN OTHER THEN
          v_errors := ARRAY_APPEND(v_errors, OBJECT_CONSTRUCT('sql', v_stmt, 'error', SQLERRM));
      END;
    END IF;
  END FOR;

  RETURN OBJECT_CONSTRUCT(
    'ok', (ARRAY_SIZE(v_errors) = 0),
    'target', v_db || '.' || v_schema,
    'dry_run', v_dry_run,
    'dropped_count', ARRAY_SIZE(v_dropped),
    'errors_count', ARRAY_SIZE(v_errors),
    'dropped', v_dropped,
    'errors', v_errors
  );
END;
$$;

/* ============================================================================
 * Sección         : UTIL — PERÚ (DEV_CNS_PER.FACTURACION)
 * ============================================================================ */

CREATE OR REPLACE PROCEDURE DEV_CNS_PER.FACTURACION.USP_UTIL_BORRAR_PROCS_CNS(DRY_RUN BOOLEAN DEFAULT TRUE)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
  v_db STRING DEFAULT 'DEV_CNS_PER';
  v_schema STRING DEFAULT 'FACTURACION';
  v_dry_run BOOLEAN DEFAULT DRY_RUN;

  v_stmt STRING;
  v_dropped ARRAY DEFAULT ARRAY_CONSTRUCT();
  v_errors ARRAY DEFAULT ARRAY_CONSTRUCT();

  v_args_raw STRING;
  v_inner STRING;
  v_part STRING;
  v_level NUMBER DEFAULT 0;
  v_i NUMBER DEFAULT 1;
  v_ch STRING;
  v_parts ARRAY;
  v_types ARRAY;
  v_type STRING;
  v_pos NUMBER;
  v_signature STRING;
BEGIN
  EXECUTE IMMEDIATE 'SHOW PROCEDURES IN SCHEMA ' || v_db || '.' || v_schema;

  LET rs RESULTSET := (
    SELECT
      NAME::STRING      AS PROC_NAME,
      ARGUMENTS::STRING AS PROC_ARGS
    FROM TABLE(RESULT_SCAN(LAST_QUERY_ID()))
  );

  FOR rec IN rs DO
    IF (UPPER(rec.PROC_NAME) = 'USP_UTIL_BORRAR_PROCS_CNS') THEN
      CONTINUE;
    END IF;

    v_args_raw := COALESCE(rec.PROC_ARGS, '()');

    IF (TRIM(v_args_raw) = '()') THEN
      v_signature := '()';
    ELSE
      v_inner := SUBSTR(v_args_raw, 2, LENGTH(v_args_raw) - 2);

      v_parts := ARRAY_CONSTRUCT();
      v_part := '';
      v_level := 0;
      v_i := 1;
      WHILE (v_i <= LENGTH(v_inner)) DO
        v_ch := SUBSTR(v_inner, v_i, 1);

        IF (v_ch = '(') THEN
          v_level := v_level + 1;
        END IF;
        IF (v_ch = ')') THEN
          v_level := v_level - 1;
        END IF;

        IF (v_ch = ',' AND v_level = 0) THEN
          v_parts := ARRAY_APPEND(v_parts, TRIM(v_part));
          v_part := '';
        ELSE
          v_part := v_part || v_ch;
        END IF;

        v_i := v_i + 1;
      END WHILE;

      IF (TRIM(v_part) <> '') THEN
        v_parts := ARRAY_APPEND(v_parts, TRIM(v_part));
      END IF;

      v_types := ARRAY_CONSTRUCT();
      IF (ARRAY_SIZE(v_parts) > 0) THEN
        FOR j IN 0..(ARRAY_SIZE(v_parts) - 1) DO
          v_part := COALESCE(v_parts[j]::STRING, '');
          v_pos := POSITION(' ' IN v_part);
          IF (v_pos > 0) THEN
            v_type := LTRIM(SUBSTR(v_part, v_pos + 1));
          ELSE
            v_type := TRIM(v_part);
          END IF;
          v_types := ARRAY_APPEND(v_types, v_type);
        END FOR;
      END IF;

      v_signature := '(' || ARRAY_TO_STRING(v_types, ', ') || ')';
    END IF;

    v_stmt := 'DROP PROCEDURE IF EXISTS ' || v_db || '.' || v_schema || '.' || rec.PROC_NAME || v_signature;

    IF (v_dry_run) THEN
      v_dropped := ARRAY_APPEND(v_dropped, OBJECT_CONSTRUCT('dry_run', TRUE, 'sql', v_stmt));
    ELSE
      BEGIN
        EXECUTE IMMEDIATE v_stmt;
        v_dropped := ARRAY_APPEND(v_dropped, OBJECT_CONSTRUCT('dry_run', FALSE, 'sql', v_stmt));
      EXCEPTION
        WHEN OTHER THEN
          v_errors := ARRAY_APPEND(v_errors, OBJECT_CONSTRUCT('sql', v_stmt, 'error', SQLERRM));
      END;
    END IF;
  END FOR;

  RETURN OBJECT_CONSTRUCT(
    'ok', (ARRAY_SIZE(v_errors) = 0),
    'target', v_db || '.' || v_schema,
    'dry_run', v_dry_run,
    'dropped_count', ARRAY_SIZE(v_dropped),
    'errors_count', ARRAY_SIZE(v_errors),
    'dropped', v_dropped,
    'errors', v_errors
  );
END;
$$;

/* ============================================================================
 * Sección         : UTIL — ECUADOR (DEV_CNS_ECU.FACTURACION)
 * ============================================================================ */

CREATE OR REPLACE PROCEDURE DEV_CNS_ECU.FACTURACION.USP_UTIL_BORRAR_PROCS_CNS(DRY_RUN BOOLEAN DEFAULT TRUE)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
  v_db STRING DEFAULT 'DEV_CNS_ECU';
  v_schema STRING DEFAULT 'FACTURACION';
  v_dry_run BOOLEAN DEFAULT DRY_RUN;

  v_stmt STRING;
  v_dropped ARRAY DEFAULT ARRAY_CONSTRUCT();
  v_errors ARRAY DEFAULT ARRAY_CONSTRUCT();

  v_args_raw STRING;
  v_inner STRING;
  v_part STRING;
  v_level NUMBER DEFAULT 0;
  v_i NUMBER DEFAULT 1;
  v_ch STRING;
  v_parts ARRAY;
  v_types ARRAY;
  v_type STRING;
  v_pos NUMBER;
  v_signature STRING;
BEGIN
  EXECUTE IMMEDIATE 'SHOW PROCEDURES IN SCHEMA ' || v_db || '.' || v_schema;

  LET rs RESULTSET := (
    SELECT
      NAME::STRING      AS PROC_NAME,
      ARGUMENTS::STRING AS PROC_ARGS
    FROM TABLE(RESULT_SCAN(LAST_QUERY_ID()))
  );

  FOR rec IN rs DO
    IF (UPPER(rec.PROC_NAME) = 'USP_UTIL_BORRAR_PROCS_CNS') THEN
      CONTINUE;
    END IF;

    v_args_raw := COALESCE(rec.PROC_ARGS, '()');

    IF (TRIM(v_args_raw) = '()') THEN
      v_signature := '()';
    ELSE
      v_inner := SUBSTR(v_args_raw, 2, LENGTH(v_args_raw) - 2);

      v_parts := ARRAY_CONSTRUCT();
      v_part := '';
      v_level := 0;
      v_i := 1;
      WHILE (v_i <= LENGTH(v_inner)) DO
        v_ch := SUBSTR(v_inner, v_i, 1);

        IF (v_ch = '(') THEN
          v_level := v_level + 1;
        END IF;
        IF (v_ch = ')') THEN
          v_level := v_level - 1;
        END IF;

        IF (v_ch = ',' AND v_level = 0) THEN
          v_parts := ARRAY_APPEND(v_parts, TRIM(v_part));
          v_part := '';
        ELSE
          v_part := v_part || v_ch;
        END IF;

        v_i := v_i + 1;
      END WHILE;

      IF (TRIM(v_part) <> '') THEN
        v_parts := ARRAY_APPEND(v_parts, TRIM(v_part));
      END IF;

      v_types := ARRAY_CONSTRUCT();
      IF (ARRAY_SIZE(v_parts) > 0) THEN
        FOR j IN 0..(ARRAY_SIZE(v_parts) - 1) DO
          v_part := COALESCE(v_parts[j]::STRING, '');
          v_pos := POSITION(' ' IN v_part);
          IF (v_pos > 0) THEN
            v_type := LTRIM(SUBSTR(v_part, v_pos + 1));
          ELSE
            v_type := TRIM(v_part);
          END IF;
          v_types := ARRAY_APPEND(v_types, v_type);
        END FOR;
      END IF;

      v_signature := '(' || ARRAY_TO_STRING(v_types, ', ') || ')';
    END IF;

    v_stmt := 'DROP PROCEDURE IF EXISTS ' || v_db || '.' || v_schema || '.' || rec.PROC_NAME || v_signature;

    IF (v_dry_run) THEN
      v_dropped := ARRAY_APPEND(v_dropped, OBJECT_CONSTRUCT('dry_run', TRUE, 'sql', v_stmt));
    ELSE
      BEGIN
        EXECUTE IMMEDIATE v_stmt;
        v_dropped := ARRAY_APPEND(v_dropped, OBJECT_CONSTRUCT('dry_run', FALSE, 'sql', v_stmt));
      EXCEPTION
        WHEN OTHER THEN
          v_errors := ARRAY_APPEND(v_errors, OBJECT_CONSTRUCT('sql', v_stmt, 'error', SQLERRM));
      END;
    END IF;
  END FOR;

  RETURN OBJECT_CONSTRUCT(
    'ok', (ARRAY_SIZE(v_errors) = 0),
    'target', v_db || '.' || v_schema,
    'dry_run', v_dry_run,
    'dropped_count', ARRAY_SIZE(v_dropped),
    'errors_count', ARRAY_SIZE(v_errors),
    'dropped', v_dropped,
    'errors', v_errors
  );
END;
$$;
