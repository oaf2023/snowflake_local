# Plan: Verificador de Duplicados — Snowflake Data Factory v9.1.0

**Proyecto:** Snowflake Data Factory — GENOMMA LAB LATAM
**Autor:** Oscar Fontana
**Fecha:** 2026-03-10
**Version:** 1.0
**Estado:** Plan — sin modificaciones realizadas

---

## 1. Objetivo

Agregar a la aplicacion Streamlit un modulo independiente de verificacion de duplicados que:

- Se activa desde un **boton dedicado en el sidebar** ("Verificar Duplicados").
- Opera sobre **todos los esquemas** (LND, STG, CNS) del pais activo.
- Descubre tablas **dinamicamente** via `INFORMATION_SCHEMA`.
- Es **100% read-only**: ningun `INSERT`, `UPDATE` ni `DELETE`.
- Sigue el patron arquitectural existente: agente nuevo + funcion UI nueva + minima modificacion en `app.py`.

---

## 2. Contexto Arquitectural

La app tiene estructura modular estricta definida en el Manual v9.1.0:

| Archivo | Rol |
|---|---|
| `app.py` | Punto de entrada (~150 lineas). Coordina agentes y UI. |
| `ajuste/agents.py` | Logica de negocio: ETLAgent, DQAgent, NovedadesAgent, ConnectionAgent. |
| `ajuste/ui_components.py` | Funciones de renderizado: render_sidebar, render_tab_*, etc. |
| `ajuste/__init__.py` | Exportaciones del paquete. |
| `ajuste/config_loader.py` | Carga de configuraciones JSON. |
| `ajuste/helpers.py` | Utilidades reutilizables. |

**Regla critica AGENTS.MD §7.3:** La conexion a Snowflake NO usa cache. Cada operacion crea y cierra su propia conexion via `ConnectionAgent.connect_snowflake(pais)`.

**Esquemas por pais:**

| Pais | LND | STG | CNS |
|---|---|---|---|
| Chile | `_SQL_CHI` o `CHILE_LND` | `CHILE_STG` | `CHILE_CNS` |
| Colombia | `COLOMBIA_LND` | `COLOMBIA_STG` | `COLOMBIA_CNS` |
| Ecuador | `ECUADOR_LND` | `ECUADOR_STG` | `ECUADOR_CNS` |
| Peru | `PERU_LND` | `PERU_STG` | `PERU_CNS` |

> Los nombres exactos de esquema se leen desde `PAISES_CONFIG` (config_loader), igual que el resto de la app.

---

## 3. Archivos a Modificar

| Archivo | Tipo de cambio | Descripcion |
|---|---|---|
| `ajuste/agents.py` | **AGREGAR** clase `DuplicateCheckAgent` + dataclass `DuplicateResult` | Nueva logica de negocio, separada de `DQAgent` |
| `ajuste/ui_components.py` | **AGREGAR** funcion `render_duplicate_check()` + boton en `render_sidebar()` | UI del feature |
| `ajuste/__init__.py` | **AGREGAR** exports de `DuplicateCheckAgent`, `DuplicateResult`, `render_duplicate_check` | Visibilidad desde `app.py` |
| `app.py` | **AGREGAR** importacion y llamada a `render_duplicate_check()` | Punto de entrada |

**Total: 4 archivos modificados. No se crean archivos nuevos.**

---

## 4. Paso 1 — Nuevo Agente: `DuplicateCheckAgent` en `agents.py`

### 4.1 Ubicacion

Al final de `ajuste/agents.py`, despues de la clase `DQAgent` y antes de `ETLAgent`.

### 4.2 Constante de Claves de Negocio

```python
# Claves de negocio conocidas por tabla.
# Para tablas no listadas: se usa duplicado exacto de fila completa.
BUSINESS_KEYS: Dict[str, List[str]] = {
    "MOVGC_VTDOCUMENTOVTACAB":          ["CCODEMPRESA", "CNUMDOC"],
    "MOVGC_VTDOCUMENTOVTADET":          ["CCODEMPRESA", "CNUMDOC", "NLINEA"],
    "RM00101":                           ["CUSTNMBR"],
    "RM00201":                           ["CUSTNMBR", "DOCNUMBR"],
    "MAEGC_PRODUCTO":                    ["CCODPROD"],
    "MAEGC_PRODUCTOEQUIV":              ["CCODPROD", "CSISTEMA"],
    "MOVGC_DOCUMENTOXDISTRIBUCION":     ["CCODEMPRESA", "CNUMDOC"],
    "MAEGC_CFCONCEPTO":                 ["CCODCONCEPTO"],
    "MAEGC_CFESTADO":                   ["CCODESTADO"],
    "MAEGC_MARCA":                      ["CCODMARCA"],
}
```

### 4.3 Dataclass de Resultado

```python
@dataclass
class DuplicateResult:
    schema:            str
    tabla:             str
    total_filas:       int
    filas_duplicadas:  int          # filas que pertenecen a grupos duplicados
    grupos_duplicados: int          # cantidad de grupos con COUNT(*) > 1
    columnas_clave:    List[str]    # columnas usadas para la comparacion
    muestra:           Optional[pd.DataFrame]  # hasta 100 filas duplicadas
    error:             Optional[str] = None

    @property
    def tiene_duplicados(self) -> bool:
        return self.grupos_duplicados > 0

    @property
    def porcentaje_duplicados(self) -> float:
        if self.total_filas == 0:
            return 0.0
        return round((self.filas_duplicadas / self.total_filas) * 100, 2)
```

### 4.4 Clase Principal

```python
class DuplicateCheckAgent:
    """
    Agente de verificacion de duplicados. Opera 100% en Snowflake via SQL.
    Solo lectura. No modifica datos.
    Inicializacion: DuplicateCheckAgent(snowflake_conn)
    """

    def __init__(self, snowflake_conn: Any):
        self.conn = snowflake_conn

    def listar_tablas(self, database: str, schema: str) -> List[str]:
        """
        Descubre tablas via INFORMATION_SCHEMA.
        Excluye tablas _OLD (backups) y vistas.
        """

    def verificar_tabla(
        self,
        schema: str,
        tabla: str,
        columnas_clave: Optional[List[str]] = None,
        incluir_muestra: bool = True
    ) -> DuplicateResult:
        """
        Verifica duplicados en una tabla.
        Si columnas_clave es None -> usa todas las columnas (fila exacta).
        Si se pasan columnas_clave -> verifica por esa business key.
        """

    def verificar_schema(
        self,
        database: str,
        schema: str,
        modo: str = "business_key"
    ) -> List[DuplicateResult]:
        """
        Itera todas las tablas del esquema y ejecuta verificar_tabla().
        modo: "business_key" usa BUSINESS_KEYS si existe, sino fila completa.
              "full_row" fuerza comparacion por todas las columnas.
        """

    def verificar_todos_schemas(
        self,
        pais: str,
        capas: List[str],
        modo: str = "business_key"
    ) -> Dict[str, List[DuplicateResult]]:
        """
        Verifica las capas indicadas del pais.
        capas: subconjunto de ["LND", "STG", "CNS"].
        Retorna: {"LND": [...], "STG": [...], "CNS": [...]}.
        """
```

### 4.5 Queries SQL Internas

**Descubrir tablas del esquema:**
```sql
SELECT TABLE_NAME
FROM {database}.INFORMATION_SCHEMA.TABLES
WHERE TABLE_SCHEMA = '{schema}'
  AND TABLE_TYPE = 'BASE TABLE'
  AND TABLE_NAME NOT LIKE '%_OLD'
  AND TABLE_NAME NOT LIKE 'TEMP_%'
ORDER BY TABLE_NAME
```

**Contar filas totales:**
```sql
SELECT COUNT(*) FROM "{schema}"."{tabla}"
```

**Contar grupos y filas duplicadas (por columnas_clave):**
```sql
SELECT
    COUNT(*)        AS grupos_dup,
    COALESCE(SUM(cnt), 0) AS filas_dup
FROM (
    SELECT {cols}, COUNT(*) AS cnt
    FROM "{schema}"."{tabla}"
    GROUP BY {cols}
    HAVING COUNT(*) > 1
) t
```

**Muestra de filas duplicadas (hasta 100):**
```sql
SELECT *
FROM "{schema}"."{tabla}"
WHERE ({cols}) IN (
    SELECT {cols}
    FROM "{schema}"."{tabla}"
    GROUP BY {cols}
    HAVING COUNT(*) > 1
)
ORDER BY {cols}
LIMIT 100
```

> `{cols}` se genera como lista separada por comas de los nombres de columna entre comillas dobles.
> Para fila completa, se obtienen las columnas via `cursor.description` tras ejecutar `SELECT * LIMIT 0`.

---

## 5. Paso 2 — Nueva Funcion UI: `render_duplicate_check()` en `ui_components.py`

### 5.1 Ubicacion

Al final de `ui_components.py`, como funcion independiente con firma:

```python
def render_duplicate_check(dup_agent: "DuplicateCheckAgent", pais: str) -> None:
    """Panel de verificacion de duplicados. Se muestra en el area principal."""
```

### 5.2 Session State Keys

| Key | Tipo | Descripcion |
|---|---|---|
| `dup_check_visible` | `bool` | El panel esta visible/oculto |
| `dup_check_resultados` | `Dict[str, List[DuplicateResult]]` o `None` | Resultados de la ultima ejecucion |
| `dup_check_running` | `bool` | Ejecucion en progreso |
| `dup_check_alcance` | `str` | `"LND"`, `"STG"`, `"CNS"` o `"TODOS"` |
| `dup_check_modo` | `str` | `"business_key"` o `"full_row"` |
| `dup_check_pais_ejecutado` | `str` | Pais con el que se ejecuto la ultima vez |

### 5.3 Layout del Panel

```
┌─────────────────────────────────────────────────────────────────────┐
│  Verificador de Duplicados · CHILE                     [X Cerrar]  │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  Alcance:  [LND]  [STG]  [CNS]  [Todos]                            │
│  Modo:     (•) Clave de negocio   ( ) Fila completa                │
│                                                                      │
│                              [  Ejecutar Verificacion  ]            │
│                                                                      │
├─────────────────────────────────────────────────────────────────────┤
│  Progreso: ████████████████░░░░  12 / 15 tablas...                 │
├─────────────────────────────────────────────────────────────────────┤
│  RESUMEN DE RESULTADOS                                               │
│                                                                      │
│  Capa  │ Tabla                    │ Filas   │ Grupos Dup │ % Dup   │
│  ─────   ─────────────────────────  ───────   ──────────   ──────  │
│  LND   │ MOVGC_VTDOCUMENTOVTACAB  │ 125,400 │ 0          │ 0.00 ✅ │
│  STG   │ MOVGC_VTDOCUMENTOVTADET  │ 890,234 │ 12         │ 0.01 ⚠️ │
│  CNS   │ RM00101                  │  18,500 │ 0          │ 0.00 ✅ │
│                                                                      │
│  [▶ Ver detalle: VTADET]          [Exportar CSV]                    │
│                                                                      │
│  ▼ Detalle: STG · MOVGC_VTDOCUMENTOVTADET (12 grupos, 26 filas)    │
│    Columnas clave: CCODEMPRESA, CNUMDOC, NLINEA                     │
│    CCODEMPRESA │ CNUMDOC  │ NLINEA │ ...                            │
│    CL001       │ DOC-0042 │ 1      │ ...  (x2 filas)               │
│    ...                                                              │
└─────────────────────────────────────────────────────────────────────┘
```

### 5.4 Logica de Renderizado (pseudocodigo)

```python
def render_duplicate_check(dup_agent, pais):

    # Encabezado con boton cerrar
    col_titulo, col_cerrar = st.columns([8, 1])
    with col_titulo:
        st.markdown(f"### Verificador de Duplicados · {pais}")
    with col_cerrar:
        if st.button("X", key="dup_close"):
            st.session_state["dup_check_visible"] = False
            st.rerun()

    st.markdown("---")

    # Controles
    col_alcance, col_modo = st.columns(2)
    with col_alcance:
        alcance = st.radio("Alcance", ["LND", "STG", "CNS", "TODOS"],
                           horizontal=True, key="dup_check_alcance")
    with col_modo:
        modo = st.radio("Modo de comparacion",
                        ["Clave de negocio", "Fila completa"],
                        horizontal=True, key="dup_check_modo_radio")
    modo_interno = "business_key" if "Clave" in modo else "full_row"

    if dup_agent.conn is None:
        st.error("Snowflake no disponible. Verificar conexion en el sidebar.")
        return

    # Boton ejecutar
    if st.button("Ejecutar Verificacion", type="primary", key="dup_run"):
        capas = ["LND", "STG", "CNS"] if alcance == "TODOS" else [alcance]
        progress = st.progress(0, text="Iniciando...")

        resultados = {}
        tablas_totales = 0
        tablas_procesadas = 0

        for capa in capas:
            resultados_capa = []
            tablas = dup_agent.listar_tablas(database, schema_del_pais_capa)
            tablas_totales += len(tablas)

            for tabla in tablas:
                cols_clave = BUSINESS_KEYS.get(tabla) if modo_interno == "business_key" else None
                resultado = dup_agent.verificar_tabla(schema, tabla, cols_clave)
                resultados_capa.append(resultado)
                tablas_procesadas += 1
                pct = tablas_procesadas / max(tablas_totales, 1)
                progress.progress(pct, text=f"{capa} · {tabla} ({tablas_procesadas}/{tablas_totales})")

            resultados[capa] = resultados_capa

        st.session_state["dup_check_resultados"] = resultados
        st.session_state["dup_check_pais_ejecutado"] = pais
        progress.progress(1.0, text="Completado.")

    # Mostrar resultados si existen
    resultados = st.session_state.get("dup_check_resultados")
    if resultados:
        _render_dup_resultados(resultados)
```

### 5.5 Funcion auxiliar `_render_dup_resultados()`

```python
def _render_dup_resultados(resultados: Dict[str, List[DuplicateResult]]) -> None:

    # Metricas resumen
    total_tablas = sum(len(v) for v in resultados.values())
    tablas_con_dup = sum(1 for v in resultados.values() for r in v if r.tiene_duplicados)
    total_grupos = sum(r.grupos_duplicados for v in resultados.values() for r in v)

    col1, col2, col3 = st.columns(3)
    col1.metric("Tablas verificadas", total_tablas)
    col2.metric("Tablas con duplicados", tablas_con_dup,
                delta=f"{tablas_con_dup} problemas" if tablas_con_dup else None,
                delta_color="inverse")
    col3.metric("Grupos duplicados totales", total_grupos)

    # Tabla resumen consolidada
    filas = []
    for capa, lista in resultados.items():
        for r in lista:
            filas.append({
                "Capa":           capa,
                "Tabla":          r.tabla,
                "Total Filas":    r.total_filas,
                "Grupos Dup.":    r.grupos_duplicados,
                "Filas Dup.":     r.filas_duplicadas,
                "% Dup.":         r.porcentaje_duplicados,
                "Columnas Clave": ", ".join(r.columnas_clave),
                "Estado":         "PROBLEMA" if r.tiene_duplicados else "OK",
                "Error":          r.error or "",
            })
    df_resumen = pd.DataFrame(filas)

    # Colorear: filas con duplicados en naranja/rojo
    st.dataframe(
        df_resumen,
        use_container_width=True,
        column_config={
            "Estado": st.column_config.TextColumn(
                "Estado", help="OK = sin duplicados, PROBLEMA = duplicados detectados"
            ),
            "% Dup.": st.column_config.NumberColumn("% Dup.", format="%.2f%%"),
        }
    )

    # Boton exportar CSV
    csv_bytes = df_resumen.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="Exportar CSV",
        data=csv_bytes,
        file_name=f"duplicados_{pais}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
        mime="text/csv",
        key="dup_export"
    )

    # Detalle expandible por tabla con duplicados
    st.markdown("#### Detalle de tablas con duplicados")
    for capa, lista in resultados.items():
        for r in lista:
            if r.tiene_duplicados and r.muestra is not None:
                with st.expander(
                    f"⚠️  {capa} · {r.tabla} — {r.grupos_duplicados} grupos "
                    f"({r.filas_duplicadas} filas, {r.porcentaje_duplicados}%)"
                ):
                    st.caption(f"Columnas clave: `{', '.join(r.columnas_clave)}`")
                    st.dataframe(r.muestra, use_container_width=True)
```

---

## 6. Paso 3 — Boton en `render_sidebar()`

### 6.1 Ubicacion exacta

En `ajuste/ui_components.py`, funcion `render_sidebar()`, **entre la linea 142 (`st.markdown("---")`) y la linea 143 (`st.caption("**INVENTARIO**")`)**. Se inserta una nueva seccion "CALIDAD DE DATOS":

```python
st.markdown("---")
st.caption("**CALIDAD DE DATOS**")

if st.button("Verificar Duplicados", use_container_width=True, key="btn_dup_check"):
    st.session_state["dup_check_visible"] = True

# Indicador del ultimo resultado (si existe)
resultados = st.session_state.get("dup_check_resultados")
if resultados:
    pais_ejec = st.session_state.get("dup_check_pais_ejecutado", "?")
    total_grupos = sum(r.grupos_duplicados
                       for lista in resultados.values()
                       for r in lista)
    if total_grupos > 0:
        st.warning(f"⚠️ {total_grupos} grupos dup. ({pais_ejec})")
    else:
        st.success(f"✅ Sin duplicados ({pais_ejec})")
```

---

## 7. Paso 4 — Integracion en `app.py`

### 7.1 Importacion (bloque try/except existente, lineas 82-100)

Agregar al import del bloque `from ajuste import (...)`:

```python
from ajuste import (
    # Agentes existentes
    ETLAgent, DQAgent, NovedadesAgent, ConnectionAgent,
    # NUEVO
    DuplicateCheckAgent,
    # UI Components existentes
    render_css, render_header, render_sidebar,
    render_tab_descarga, render_tab_reportes,
    render_tab_novedades, render_tab_diagnostico,
    # NUEVO
    render_duplicate_check,
)
```

### 7.2 Llamada en `main()` (entre linea 214 y 217)

```python
    with tab4:
        render_tab_diagnostico(agent)

    # ── Verificador de duplicados (panel independiente, sobre tabs) ──────
    if st.session_state.get("dup_check_visible"):
        st.markdown("---")
        dup_agent = DuplicateCheckAgent(snowflake_conn)
        render_duplicate_check(dup_agent, selected_pais or "")

    # ── Footer ──────────────────────────────────────────────────────────
    st.markdown(...)
```

---

## 8. Paso 5 — Actualizar `__init__.py`

```python
from .agents import (
    ExecutionMeta, ConnectionResult, QueryResult, Novedad,
    ConnectionAgent, NovedadesAgent, DQAgent, ETLAgent,
    DuplicateCheckAgent,   # NUEVO
    DuplicateResult,       # NUEVO
    get_chunk_size, ORDEN_DESCARGA,
)
from .ui_components import (
    render_css, render_header, render_sidebar,
    render_tab_descarga, render_tab_reportes,
    render_tab_novedades, render_tab_diagnostico,
    render_duplicate_check,   # NUEVO
)

__all__ = [
    # ... existentes ...
    "DuplicateCheckAgent",
    "DuplicateResult",
    "render_duplicate_check",
]
```

---

## 9. Diagrama de Flujo Completo

```
Usuario hace clic en [Verificar Duplicados] (sidebar)
        │
        ▼
st.session_state["dup_check_visible"] = True  →  st.rerun()
        │
        ▼
app.py detecta el estado → instancia DuplicateCheckAgent(snowflake_conn)
        │
        ▼
render_duplicate_check(dup_agent, pais) muestra el panel
        │
        ▼
Usuario elige:  Alcance [LND | STG | CNS | TODOS]
                Modo    [Clave de negocio | Fila completa]
        │
        ▼
[Ejecutar Verificacion] → DuplicateCheckAgent.verificar_todos_schemas(pais, capas, modo)
        │
        ├── ConnectionAgent patron: conn ya establecida en app.py
        ├── INFORMATION_SCHEMA.TABLES → lista dinamica (excluye _OLD, TEMP_)
        ├── Por cada tabla:
        │     ├── Si modo = business_key y tabla en BUSINESS_KEYS → usa esas cols
        │     ├── Si modo = business_key y tabla NO en BUSINESS_KEYS → usa fila completa
        │     └── Si modo = full_row → obtiene columnas via cursor.description, usa todas
        │
        ├── SQL: GROUP BY {cols} HAVING COUNT(*) > 1
        ├── Retorna DuplicateResult por cada tabla
        └── Progreso via st.progress()
        │
        ▼
st.session_state["dup_check_resultados"] = resultados
        │
        ▼
_render_dup_resultados():
  - Metricas: tablas verificadas / tablas con dup / grupos totales
  - Tabla resumen con coloreado condicional
  - Boton [Exportar CSV] con st.download_button
  - Expanders por tabla con duplicados (muestra hasta 100 filas)
        │
        ▼
Sidebar actualiza indicador: ⚠️ N grupos dup. o ✅ Sin duplicados
```

---

## 10. Tabla de Consideraciones Tecnicas

| Punto | Decision | Razon |
|---|---|---|
| Patron de conexion | Usa `snowflake_conn` ya establecida en `app.py` | AGENTS.MD §7.3 — sin cache, sigue el patron existente |
| Descubrimiento de tablas | `INFORMATION_SCHEMA.TABLES` dinamico | Detecta TODAS las tablas, no solo las del `config_descarga.json` |
| Filtrado de tablas | `NOT LIKE '%_OLD'` y `NOT LIKE 'TEMP_%'` | Excluye backups y temporales del ETL |
| Cero escritura | Solo `SELECT` | El agente nunca modifica datos en Snowflake |
| Tablas vacias | Si `COUNT(*) = 0` → `DuplicateResult(total_filas=0, grupos_dup=0)` | Evita division por cero en porcentaje |
| Tablas con error | Captura la excepcion en `DuplicateResult.error` | El proceso continua con las demas tablas |
| Muestra de duplicados | Opcional (`incluir_muestra=True` por defecto) | Se puede desactivar para schemas grandes |
| Performance | Queries ejecutan en Snowflake sin traer datos a Python | Consistente con modo Snowpark de la app |
| Indicador en sidebar | Se actualiza con el resultado de la ULTIMA ejecucion | Persiste entre navegaciones entre tabs |
| Boton cerrar | Limpia `dup_check_visible` + `st.rerun()` | Mantiene el panel limpio al cerrar |
| Exportacion | `st.download_button` con CSV del DataFrame resumen | No requiere libreria extra, usa pandas |
| Columnas multilinea | Se usan comillas dobles en SQL (`"COLUMNA"`) | Compatibilidad Snowflake case-insensitive |

---

## 11. Orden de Implementacion Recomendado

1. Agregar `BUSINESS_KEYS` y `DuplicateResult` en `agents.py`.
2. Agregar clase `DuplicateCheckAgent` completa en `agents.py` (metodos uno por uno).
3. Agregar `_render_dup_resultados()` en `ui_components.py` (funcion privada auxiliar).
4. Agregar `render_duplicate_check()` en `ui_components.py`.
5. Agregar boton en `render_sidebar()` en `ui_components.py`.
6. Actualizar `__init__.py` con los nuevos exports.
7. Actualizar `app.py`: importacion + llamada en `main()`.
8. Prueba: ejecutar `streamlit run app.py` y verificar que el boton aparece y el panel se activa.

---

*Documento generado el 2026-03-10 — Solo lectura, sin modificaciones al codigo.*
