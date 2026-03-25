# Claude_cambios.md — Registro de Cambios por Sesión de IA

**Proyecto**: Snowflake Data Factory ETL
**Ruta**: `C:\Ciencia de Datos\SnowFlake_local\`
**Modelo**: Claude Sonnet 4.6
**Fecha de generación**: 2026-02-28

---

## Resumen Ejecutivo

Durante dos sesiones de análisis se encontraron y corrigieron **5 bugs confirmados**, **4 problemas de calidad** y **1 mejora menor**, además de resolver una cadena de errores de runtime relacionados con schemas de acceso administrado en Snowflake (`_ERP_CHI`, `GNM_CHI`, `FACTURACION`).

---

## SESIÓN 1 — Análisis y corrección de bugs estáticos

### BUG 1 · `.applymap()` deprecado → `.map()`

**Archivo**: [ajuste/ui_components.py](ajuste/ui_components.py)
**Severidad**: Alta — rompe en pandas ≥ 2.2
**Líneas afectadas**: ~482 y ~760

**Problema**: `DataFrame.style.applymap()` fue deprecado en pandas 2.1 y eliminado en 2.2. Generaba `FutureWarning` y rompería la app al actualizar pandas.

```python
# ANTES (línea ~482)
df_res.style.applymap(lambda v: ..., subset=["estado"])

# DESPUÉS
df_res.style.map(lambda v: ..., subset=["estado"])
```

```python
# ANTES (línea ~760)
df_diag.style.applymap(color_status, subset=status_cols)

# DESPUÉS
df_diag.style.map(color_status, subset=status_cols)
```

También se añadió `import logging` y `logger = logging.getLogger(__name__)` al inicio del archivo.

---

### BUG 2 · `execute_report_snowflake_sp()` sin protección de excepciones

**Archivo**: [ajuste/ui_components.py](ajuste/ui_components.py)
**Severidad**: Alta — crash con traceback al usuario
**Línea afectada**: ~614

**Problema**: Si Snowflake lanzaba cualquier excepción no prevista dentro de `execute_report_snowflake_sp()`, toda la pestaña "Reportes CNS" se caía con traceback crudo al usuario.

```python
# ANTES
result = agent.execute_report_snowflake_sp(pais, reporte_sel, params)

# DESPUÉS
try:
    result = agent.execute_report_snowflake_sp(pais, reporte_sel, params)
except Exception as exc:
    logger.error("execute_report_snowflake_sp falló: %s", exc, exc_info=True)
    st.error(f"Error inesperado ejecutando reporte: {exc}")
    continue
```

---

### BUG 3 · `_build_create_table_sql()` genera DDL inválido con `meta_rows` vacío

**Archivo**: [ajuste/agents.py](ajuste/agents.py)
**Severidad**: Alta — DDL inválido enviado a Snowflake
**Función**: `_build_create_table_sql()`

**Problema**: Si `meta_rows` era `None` o `[]`, la función generaba un `CREATE TABLE` sin columnas, que es DDL inválido y fallaba silenciosamente.

```python
# AÑADIDO al inicio de la función
def _build_create_table_sql(database, schema, table, meta_rows):
    if not meta_rows:
        raise ValueError(
            f"meta_rows vacío para tabla '{table}': no se puede generar DDL válido"
        )
    ...
```

---

### BUG 4 · `snowflake_config` dict construido 11 veces sin usarse (dead code)

**Archivo**: [ajuste/agents.py](ajuste/agents.py)
**Severidad**: Media — confusión y lecturas de env vars innecesarias
**Ocurrencias**: 11 bloques inline eliminados

**Problema**: En cada método de la clase `SnowflakeAgentV9` se construía un dict `snowflake_config = {"account": get_env(...), ...}` que leía variables de entorno pero **nunca se pasaba a ningún conector**. La conexión real viene de `self.snowflake_conn` ya existente.

```python
# ANTES (repetido 11 veces en distintos métodos)
snowflake_config = {
    "account":   get_env("SNOWFLAKE_ACCOUNT"),
    "user":      get_env("SNOWFLAKE_USER"),
    "password":  get_env("SNOWFLAKE_PASSWORD"),
    "warehouse": get_env("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH"),
    "role":      get_env("SNOWFLAKE_ROLE", "SYSADMIN"),
}

# DESPUÉS — función de módulo extraída (usada donde sea necesario)
def _build_sf_config() -> Dict[str, Any]:
    """Construye el dict de configuración de Snowflake desde variables de entorno."""
    return {
        "account":   get_env("SNOWFLAKE_ACCOUNT"),
        "user":      get_env("SNOWFLAKE_USER"),
        "password":  get_env("SNOWFLAKE_PASSWORD"),
        "warehouse": get_env("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH"),
        "role":      get_env("SNOWFLAKE_ROLE", "SYSADMIN"),
    }
```

---

### BUG 5 · Campo `"enabled"` faltante en 7 de 9 reportes

**Archivo**: [config/reportes_config.json](config/reportes_config.json)
**Severidad**: Media — null-checks forzados en código

**Problema**: Solo "💰 Obtener Precio Lista" tenía `"enabled": false`. Los otros 7 reportes no tenían el campo, lo que requería null-checks defensivos y podía romper silenciosamente si el código asumía que `"enabled"` siempre existía.

**Fix**: Se añadió `"enabled": true` a los 7 reportes restantes.

---

### CALIDAD 1 · Instancias críticas de `except Exception` sin logging

**Archivo**: [ajuste/agents.py](ajuste/agents.py)
**Severidad**: Media — errores silenciosos difíciles de diagnosticar

Se añadieron `logger.debug()` en los catches más críticos que hacían `return None` sin registrar nada:
- `_try_parse_float()` — conversión numérica silenciosa
- `_safe_int()` — conversión entera silenciosa
- Conversión datetime (~línea 366) — fechas que fallan sin traza

---

### CALIDAD 2 · `.copy()` innecesario en `_align_df_to_existing_sf_table()`

**Archivo**: [ajuste/agents.py](ajuste/agents.py)
**Severidad**: Baja — duplicación RAM para tablas grandes

```python
# ANTES
return pd.DataFrame(aligned_dict, index=_df.index).copy()

# DESPUÉS
return pd.DataFrame(aligned_dict, index=_df.index)
```

---

### CALIDAD 3 · `@lru_cache` sin forma de invalidar configuración

**Archivo**: [ajuste/config_loader.py](ajuste/config_loader.py)
**Severidad**: Baja — requiere reinicio para recargar JSONs

**Fix**: Se añadió función `invalidar_cache_configuracion()`:

```python
def invalidar_cache_configuracion() -> None:
    """Limpia el caché de cargar_configuraciones (útil para recargar JSONs sin reiniciar)."""
    cargar_configuraciones.cache_clear()
    logger.info("Cache de configuraciones invalidado — se recargará en la próxima llamada")
```

---

### CALIDAD 4 · `MAEGC_CFCONCEPTO` en formato lista de listas (inconsistente)

**Archivo**: [config/config_descarga.json](config/config_descarga.json)
**Países afectados**: Chile, Colombia, Ecuador, Perú

**Problema**: `MAEGC_CFCONCEPTO` usaba lista de listas mientras todas las demás tablas usaban lista simple, requiriendo lógica especial en el parser.

```json
// ANTES (todos los países)
"MAEGC_CFCONCEPTO": [
  ["6",  "fInicial",     "datetime", ...],
  ["20", "fUsuarioReg",  "datetime", ...]
]

// DESPUÉS — solo la columna más reciente (fUsuarioReg)
"MAEGC_CFCONCEPTO": ["20", "fUsuarioReg", "datetime", "", "", "", "NO", ""]
```

---

### MEJORA M1 · Versión inconsistente en docstring de `main()`

**Archivo**: [app.py](app.py)
**Línea**: ~141

```python
# ANTES
"""... v8.2.0-SNOWPARK-ADVANCED ..."""

# DESPUÉS
"""... v9.0.0 ..."""
```

---

## SESIÓN 2 — Corrección de errores de runtime en producción

### FIX-RT-1 · NOT NULL fillna en fallback `_load_to_snowflake_via_put_copy_into_csv`

**Archivo**: [ajuste/agents.py](ajuste/agents.py)
**Líneas**: ~3723–3746
**Contexto**: Error reportado: `IntegrityError: NULL result in a non-nullable column`

**Causa**: `_align_df_to_existing_sf_table()` introduce `pd.NA` para columnas del esquema Snowflake que no existen en el DataFrame (columnas nuevas o renombradas). El path principal tenía `_coerce_df_to_sql_metadata()` para hacer fillna, pero el fallback `PUT/COPY INTO` no.

**Fix**: Bloque NOT NULL fillna insertado entre `_align_df_to_existing_sf_table` y `df.to_csv()`:

```python
# Re-rellenar columnas NOT NULL que _align_df_to_existing_sf_table
# pudo haber introducido como pd.NA.
try:
    _fallback_meta = self._read_sql_metadata(tbl) or []
    for _r in _fallback_meta:
        _raw_col = _r.get("NOMBRE_COLUMNA") or ""
        if not _raw_col:
            continue
        _col = validate_column_name(_raw_col)
        if _col not in df.columns:
            continue
        if str(_r.get("PERMITE_NULOS", "YES")).upper() == "NO":
            _t = (_r.get("TIPO_DATO") or "").lower()
            if any(x in _t for x in ("int","num","dec","float","real","money","bit")):
                _fill: Any = 0
            elif any(x in _t for x in ("date", "time")):
                _fill = "1900-01-01"
            else:
                _fill = ""
            df[_col] = df[_col].fillna(_fill)
except Exception as exc_fill:
    logger.warning(
        f"No se pudo rellenar columnas NOT NULL en fallback para {tbl}: {exc_fill}"
    )
```

---

### FIX-RT-2 · `MAEGC_MARCA` filtraba por fecha cuando no debería

**Archivos**: [config/config_descarga.json](config/config_descarga.json) + [ajuste/agents.py](ajuste/agents.py)
**Error observado**: `MAEGC_MARCA: 0 filas — LND+STG · 📅 fUsuarioReg ≥ 2022-02-28 (−48 meses)`

#### Fix A — JSON: cambiar a `[]` para deshabilitar filtro

```json
// ANTES (Chile, Colombia, Perú)
"MAEGC_MARCA": ["4", "fUsuarioReg", "datetime", ...]

// DESPUÉS
"MAEGC_MARCA": []
```

#### Fix B — Python: respetar `[]` explícito como "sin filtro"

**Función**: `_resolve_temporal_where_clause()` en [ajuste/agents.py](ajuste/agents.py)

**Problema**: Aunque `columnas_fecha_filtro` tenía `[]` para la tabla, el código siempre añadía `default_col` (la columna de fecha global por defecto) al final de los candidatos, ignorando el `[]` explícito.

```python
# ANTES — default_col siempre se añade
candidates = _extract_candidates(raw_map)
candidates.append(str(default_col).strip())

# DESPUÉS — solo se añade default_col si la tabla NO tiene configuración explícita
_keys_to_try = [base_norm, base, base.upper()]
_has_explicit_config = any(k in por_tabla for k in _keys_to_try)
raw_map = (
    por_tabla.get(base_norm)
    or por_tabla.get(base)
    or por_tabla.get(base.upper())
)
candidates = _extract_candidates(raw_map)
if default_col and not _has_explicit_config:
    candidates.append(str(default_col).strip())
candidates = [c for c in candidates if c]
col = candidates[0] if candidates else ""
```

**Regla resultante**: `[]` en `columnas_fecha_filtro` = sin filtro de fecha para esa tabla. Ausencia de entrada = heredar `default_col` global.

---

### FIX-RT-3 · Auto-rebuild de tablas con DDL antiguo (NOT NULL constraint)

**Archivo**: [ajuste/agents.py](ajuste/agents.py)
**Líneas**: ~3783–3821
**Errores disparadores**:
- `GL00100: LND falló — write_pandas exception: invalid identifier '_erp_chi' | fallback: IntegrityError: NULL result in a non-nullable column, Row 1, column "GL00100"["ACTINDX":1]`
- `RM00101: CNS falló — write_pandas exception: invalid identifier 'facturacion' | fallback: IntegrityError: NULL result in a non-nullable column, Row 1, column "RM00101"["CUSTNMBR":1]`
- `MAEGC_CFPARAMETRO: LND falló — write_pandas exception: invalid identifier '_erp_chi' | fallback: IntegrityError: NULL result in a non-nullable column, Row 1, column "MAEGC_CFPARAMETRO"["CPARAMETRO":1]`

**Diagnóstico de la cadena de error**:

```
write_pandas
  └─ intenta crear TEMP STAGE en schema managed-access (_ERP_CHI / GNM_CHI / FACTURACION)
     └─ falla con "invalid identifier '_erp_chi'" (lowercase sin comillas no permitido)
        └─ activa fallback _load_to_snowflake_via_put_copy_into_csv
           └─ COPY INTO falla con "NULL result in a non-nullable column"
              └─ CAUSA: tabla en Snowflake tiene DDL antiguo con NOT NULL
                 (creada con _build_create_table_sql que forzaba NOT NULL)
                 + schema managed-access → RENAME falla → estrategia "delete"
                 → DELETE FROM preserva estructura (incluyendo NOT NULL)
```

**Fix**: Cuando COPY INTO falla por NOT NULL, hacer DROP+RECREATE sin constraints y reintentar:

```python
try:
    cur.execute(copy_sql)
    copy_rows = cur.fetchall() or []
except Exception as exc_copy:
    _copy_err = str(exc_copy).lower()
    _is_not_null_err = (
        "non-nullable" in _copy_err
        or "not-null"  in _copy_err
        or "null result" in _copy_err
    )
    if _is_not_null_err:
        try:
            logger.warning(
                f"COPY INTO falló por NOT NULL en {db}.{sch}.{tbl}; "
                "reconstruyendo tabla sin constraints NOT NULL y reintentando."
            )
            _rebuild_ddl = self._build_create_table_ddl_from_sql_metadata(
                database=db, schema=sch, table=tbl, df_columns=list(df.columns)
            )
            if not _rebuild_ddl:
                _rebuild_ddl = self._build_ddl_from_df_dtypes(
                    database=db, schema=sch, table=tbl, df=df
                )
            if _rebuild_ddl:
                cur.execute(f"DROP TABLE IF EXISTS {table_fqn}")
                self.snowflake_conn.commit()
                cur.execute(_rebuild_ddl)
                self.snowflake_conn.commit()
                cur.execute(copy_sql)
                copy_rows = cur.fetchall() or []
                logger.info(
                    f"Tabla {db}.{sch}.{tbl} reconstruida sin NOT NULL; "
                    "COPY INTO exitoso."
                )
            else:
                raise exc_copy
        except Exception as exc_rebuild:
            raise RuntimeError(
                f"COPY INTO falló por NOT NULL y reconstrucción también falló: "
                f"{exc_rebuild}"
            ) from exc_copy
    else:
        raise
```

**Nota**: La primera ejecución después del fix verá en logs `"reconstruyendo tabla sin constraints NOT NULL"`. A partir de ahí la tabla queda sin NOT NULL y las siguientes ejecuciones son limpias.

---

### FIX-RT-4 · Tablas de catálogo sin filtro de fecha en `config_descarga.json`

**Archivo**: [config/config_descarga.json](config/config_descarga.json)
**Impacto**: Tablas de catálogo que no tienen histórico por fecha retornaban 0 filas.

Las siguientes tablas se configuraron con `[]` (sin filtro de fecha) en todos los países que las apliquen:

| Tabla | Países modificados |
|-------|--------------------|
| `MAEGC_MARCA` | Chile, Colombia, Perú (Ecuador ya era `[]`) |
| `MAEGC_PRODUCTO` | Chile, Colombia, Ecuador |
| `GL00100` | Chile, Colombia, Ecuador, Perú |
| `RM00101` | Chile, Colombia, Ecuador, Perú |
| `MOVGC_INVALMACENXLOTE` | Chile, Colombia, Ecuador |
| `RM00106` | Chile, Colombia |
| `RM40401` | Chile, Colombia, Ecuador |
| `MAEGC_CFESTADO` | Todos |
| `MAEGC_CFTIPODOCUMENTO` | Todos |

---

## Tabla Resumen de Archivos Modificados

| Archivo | Sesión | Cambios |
|---------|--------|---------|
| [ajuste/agents.py](ajuste/agents.py) | 1 + 2 | BUG3, BUG4, CALIDAD1, CALIDAD2, FIX-RT-1, FIX-RT-2B, FIX-RT-3 |
| [ajuste/ui_components.py](ajuste/ui_components.py) | 1 | BUG1 (×2), BUG2 |
| [ajuste/config_loader.py](ajuste/config_loader.py) | 1 | CALIDAD3 |
| [config/reportes_config.json](config/reportes_config.json) | 1 | BUG5 (7 entradas) |
| [config/config_descarga.json](config/config_descarga.json) | 1 + 2 | CALIDAD4, FIX-RT-2A, FIX-RT-4 |
| [app.py](app.py) | 1 | M1 (versión docstring) |

---

## Contexto Técnico — Arquitectura Relevante

### Schemas Managed-Access en Snowflake

Los schemas `_ERP_CHI`, `GNM_CHI`, y `FACTURACION` tienen **acceso administrado** (`MANAGED ACCESS`). Esto implica:

- `write_pandas` (snowflake-connector-python) falla al crear TEMP STAGEs porque usa identificadores en minúscula sin comillas dobles.
- `RENAME TABLE` también falla → el código cae en estrategia `"delete"` (`DELETE FROM` + re-insert).
- `DELETE FROM` limpia datos pero **preserva la estructura DDL**, incluyendo constraints `NOT NULL` de versiones anteriores.

### Función `_sfq()` — Identificadores con comillas dobles

La función `_sfq("DB", "SCHEMA", "TABLE")` genera `"DB"."SCHEMA"."TABLE"` con comillas dobles, permitiendo que el fallback funcione con schemas managed-access.

### Función `_build_create_table_ddl_from_sql_metadata()` vs `_build_create_table_sql()`

| Función | NOT NULL | Uso recomendado |
|---------|----------|-----------------|
| `_build_create_table_ddl_from_sql_metadata()` | **NO fuerza** NOT NULL | Usada en nuevas cargas |
| `_build_create_table_sql()` *(legacy)* | **SÍ fuerza** NOT NULL | Versiones antiguas — causa de tablas corruptas |

### Estrategia de 3 capas para NOT NULL

1. **`_coerce_df_to_sql_metadata()`** → rellena NOT NULL antes de `write_pandas` (ruta principal)
2. **NOT NULL fillna en fallback** → rellena NOT NULL antes de `df.to_csv()` (ruta fallback)
3. **Auto-rebuild en COPY INTO** → DROP+RECREATE sin NOT NULL cuando el constraint viene de DDL antiguo

---

## Verificación Post-Fix

- [ ] Ejecutar `streamlit run app.py` — debe arrancar sin `FutureWarning: DataFrame.applymap`
- [ ] Pestaña "Reportes CNS" — ejecutar un SP y verificar que errores muestran `st.error()` en vez de traceback
- [ ] Pestaña "Descarga de Tablas" — tabla de resultados con colores de estado funcional
- [ ] Pestaña "Diagnóstico" — tabla de estados coloreados funcional
- [ ] Verificar en logs que `GL00100`, `RM00101`, `MAEGC_CFPARAMETRO` muestran `"Tabla reconstruida sin NOT NULL; COPY INTO exitoso"` en primera ejecución
- [ ] Verificar que `MAEGC_MARCA` descarga sin filtro de fecha (no debe aparecer `📅 fUsuarioReg ≥`)
- [ ] Segunda ejecución debe ser completamente limpia (sin reconstrucciones)
