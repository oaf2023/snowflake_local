<!-- ============================================================================
Archivo         : INSTRUCTIVO_STORED_PROCEDURES_SNOWFLAKE.md
Descripción     : Instructivo de instalación y ejecución de Stored Procedures (Reportes CNS) en Snowflake.
Autor           : AI Agent / Oscar Fontana
Fecha           : 2026-02-26
Versión         : 1.0.0
Lenguaje        : Markdown
Uso             : Leer y seguir los pasos para desplegar y ejecutar los SPs definidos en scripts/snowflake_reportes_stored_procedures.sql.
============================================================================ -->

# Instructivo — Instalación y Ejecución de Stored Procedures (Reportes CNS) en Snowflake

## 1) Objetivo
Desplegar y ejecutar Stored Procedures (Snowflake Scripting) que **materializan** reportes en tablas `*_CNS` por país, leyendo desde `DEV_LND._ERP_{PAIS}` y escribiendo en `DEV_CNS_{PAIS}.FACTURACION`.

- Script a ejecutar: [scripts/snowflake_reportes_stored_procedures.sql](scripts/snowflake_reportes_stored_procedures.sql)
- Versión del script (cabecera): `1.0.6`

## 2) Qué se instala
El script crea/reemplaza procedimientos del tipo:
- `DEV_CNS_CHI.FACTURACION.<SP_NAME>`
- `DEV_CNS_COL.FACTURACION.<SP_NAME>`
- `DEV_CNS_PER.FACTURACION.<SP_NAME>`
- `DEV_CNS_ECU.FACTURACION.<SP_NAME>`

Cada SP, al ejecutarse:
- **Crea o reemplaza** la tabla destino `*_CNS` en el schema `FACTURACION` del país.
- Devuelve un `STRING` con:
  - `OK` si pudo generar el reporte
  - `MISSING TABLES: ...` si faltan tablas/vistas requeridas en `DEV_LND._ERP_{PAIS}` (en ese caso, crea una tabla destino vacía con el esquema esperado)

## 3) Prerrequisitos
### 3.1 Objetos esperados
- Base/Landing: `DEV_LND` con esquemas como `_ERP_CHI`, `_ERP_COL`, `_ERP_PER`, `_ERP_ECU`.
- Bases CNS destino: `DEV_CNS_CHI`, `DEV_CNS_COL`, `DEV_CNS_PER`, `DEV_CNS_ECU`.
- En cada base CNS, schema destino: `FACTURACION`.

Si tu naming es distinto (por ejemplo `PRD_LND` o `UAT_CNS_CHI`), debes adaptar el script antes de ejecutarlo.

### 3.2 Permisos mínimos (conceptual)
Para ejecutar el **despliegue** (crear/reemplazar SPs), el rol usado debe poder:
- `CREATE PROCEDURE` en `DEV_CNS_{PAIS}.FACTURACION`
- `CREATE TABLE` en `DEV_CNS_{PAIS}.FACTURACION`
- `USAGE` en base y schema destino
- Acceso de lectura a las tablas/vistas en `DEV_LND._ERP_{PAIS}` que cada SP consulta

Importante:
- Los SPs están definidos con `EXECUTE AS OWNER`. Eso implica que, al ejecutar el SP, se usarán los permisos del **owner** del SP.
- En **Managed Access Schema**, los grants suelen requerir que el rol correcto (típicamente owner del schema o SECURITYADMIN) otorgue privilegios.

## 4) Preparación (SQL recomendado)
Ejecuta en Snowflake (Snowsight Worksheet) con un rol administrativo (ajusta nombres de warehouse/roles según tu entorno):

1) Selección de contexto:
- `USE ROLE SYSADMIN;`
- `USE WAREHOUSE <TU_WAREHOUSE>;`

2) Verificar existencia de bases y schemas destino (ejemplo para Perú):
- `SHOW DATABASES LIKE 'DEV_CNS_PER';`
- `SHOW SCHEMAS IN DATABASE DEV_CNS_PER LIKE 'FACTURACION';`

3) (Opcional) Crear bases/schemas si no existen:
- `CREATE DATABASE IF NOT EXISTS DEV_CNS_PER;`
- `CREATE SCHEMA IF NOT EXISTS DEV_CNS_PER.FACTURACION;`

4) (Opcional) Grants base para el rol que desplegará el script:
- `GRANT USAGE ON DATABASE DEV_CNS_PER TO ROLE <ROL_DEPLOY>;`
- `GRANT USAGE, CREATE TABLE, CREATE PROCEDURE ON SCHEMA DEV_CNS_PER.FACTURACION TO ROLE <ROL_DEPLOY>;`

Repite lo anterior para `DEV_CNS_CHI`, `DEV_CNS_COL`, `DEV_CNS_ECU`.

## 5) Instalación / Despliegue (ejecutar el script)
### Opción A — Snowsight (recomendado)
1) Abre **Snowsight → Worksheets**.
2) Selecciona el rol y warehouse con permisos de deploy.
3) Copia y ejecuta el contenido completo de:
   - [scripts/snowflake_reportes_stored_procedures.sql](scripts/snowflake_reportes_stored_procedures.sql)

Notas:
- El script es idempotente: usa `CREATE OR REPLACE`.
- Si el script falla, revisa el primer error (suele ser permisos o un objeto inexistente).

### Opción B — SnowSQL / CLI
Si tienes SnowSQL o un CLI disponible, ejecuta el archivo apuntando a tu cuenta:
- `snowsql -f scripts/snowflake_reportes_stored_procedures.sql`

(La configuración exacta depende de tu instalación/SSO; usa el método estándar de tu organización.)

## 6) Ejecución de reportes (CALL) y validación
### 6.1 Ejemplos rápidos
1) Reportes sin parámetros (ejemplo: Stock — Perú)
- `CALL DEV_CNS_PER.FACTURACION.USPGC_LISTARSTOCKXALMACENLOTEMACROS();`
- `SELECT * FROM DEV_CNS_PER.FACTURACION.INV_STOCK_ALMACEN_CNS LIMIT 50;`

2) Reportes con fechas (ejemplo: Cartera — Ecuador)
- `CALL DEV_CNS_ECU.FACTURACION.USP_REPORTECARTERAMACROS('2026-01-01'::DATE,'2026-01-31'::DATE);`
- `SELECT * FROM DEV_CNS_ECU.FACTURACION.FIN_CARTERA_CNS LIMIT 50;`

### 6.2 Interpretación del resultado del CALL
- `OK`: se materializó la tabla destino.
- `MISSING TABLES: ...`: faltan tablas/vistas en `DEV_LND._ERP_{PAIS}`; el SP creó una tabla destino vacía (estructura esperada) para no romper consumidores.

## 7) Mapa de SPs (nombres y tablas destino)
Los siguientes SPs están disponibles por país (mismo nombre, distinto `DEV_CNS_{PAIS}`):

- Clientes
  - `USPGC_LISTARCLIENTESMACROS()` → `CTE_CLIENTES_CNS`
- Producto detallado
  - `USPGC_LISTARPRODUCTODETALLADOMACROS()` → `INV_PRODUCTO_DETALLADO_CNS`
- Reporte Único Ventas
  - `USPGC_RPTREPORTEUNICODEVENTASMACROS(FDESDE DATE, FHASTA DATE)` → `RPT_REPORTE_UNICODE_VENTAS_CNS`
- Stock x almacén/lote
  - `USPGC_LISTARSTOCKXALMACENLOTEMACROS()` → `INV_STOCK_ALMACEN_CNS`
- Precio lista
  - `USPGC_OBTENERPRECIOLISTAMACROS()` → `INV_PRECIO_LISTA_CNS`
- Cartera
  - `USP_REPORTECARTERAMACROS(FDESDE DATE, FHASTA DATE)` → `FIN_CARTERA_CNS`
- Libro Diario
  - `USPLOC_RPTLIBRODIARIOMACROS(FDESDE DATE, FHASTA DATE)` → `FIN_LIBRO_DIARIO_CNS`
- Cuenta Contraloría
  - `USP_CUENTACONTRALORIAMACROS(FDESDE DATE, FHASTA DATE)` → `FIN_CUENTA_CONTRALORIA_CNS`

## 8) Troubleshooting (errores comunes)
### 8.1 “Not authorized in a managed access schema”
Causa típica: el schema destino es **Managed Access** y el rol que despliega no tiene privilegios suficientes.

Acciones:
- Asegura que el rol de deploy tenga `USAGE` en DB y schema, y `CREATE PROCEDURE`/`CREATE TABLE` en el schema.
- Si la política de tu org lo requiere, pide a SECURITYADMIN/owner del schema que otorgue los grants.

### 8.2 “Object does not exist” / “SQL compilation error” al ejecutar el script
Causa típica: faltan bases/schemas destino o cambió el naming.

Acciones:
- Verifica que existan `DEV_CNS_{PAIS}.FACTURACION`.
- Si tu entorno usa otros nombres, adapta el script antes del deploy.

### 8.3 El SP devuelve `MISSING TABLES: ...`
Causa típica: aún no se cargaron (o no existen) tablas en `DEV_LND._ERP_{PAIS}`.

Acciones:
- Confirma que la ingesta a LND esté completa para ese país.
- Verifica que las tablas listadas existan en `DEV_LND.INFORMATION_SCHEMA.TABLES`.

### 8.4 Datos vacíos pero sin error
Causa típica: filtros del SP (fechas/rangos/condiciones) dejan el set vacío.

Acciones:
- Prueba un rango de fechas más amplio.
- Ejecuta `SELECT COUNT(*)` sobre tablas origen para validar que hay datos.

## 9) Operación recomendada (runbook corto)
- Paso 1: Deploy del script (una vez por versión).
- Paso 2: Ejecutar `CALL` del SP requerido (por país) cada vez que se quiera refrescar el reporte.
- Paso 3: Consumir la tabla `*_CNS` resultante.

---
Si quieres, puedo añadir en este instructivo un bloque de “Grants exactos” según el rol real que estés usando (dime el nombre del rol y si los schemas son managed access).