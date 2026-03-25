# ============================================================================
# Archivo         : ui_components.py
# Descripción     : Componentes de interfaz (UI) para Streamlit
# Autor           : AI Agent / Oscar Fontana
# Fecha           : 2026-02-27
# Versión         : 9.1.5
# Lenguaje        : Python 3.10+
# Uso             : from ajuste.ui_components import render_css, render_header, ...
# ============================================================================
"""Componentes de interfaz de usuario para Snowflake Data Factory."""

import importlib.util
import logging
import re
from datetime import date, timedelta, datetime
import pandas as pd
import streamlit as st

logger = logging.getLogger(__name__)

# Importaciones locales
from ajuste.css_styles import PROFESSIONAL_CSS
from ajuste.helpers import get_git_sha
from ajuste.agents import (
    ETLAgent, DQAgent, NovedadesAgent,
    DuplicateCheckAgent, DuplicateResult,
    get_chunk_size, ORDEN_DESCARGA,
)
from ajuste.config_loader import cargar_configuraciones

# Config global
_CONFIG = cargar_configuraciones()
PAISES_CONFIG = _CONFIG.get("paises_config", {})
REPORTES_CONFIG = _CONFIG.get("reportes_config", {})
TABLAS_TECNICAS_LND = _CONFIG.get("tablas_tecnicas_lnd", [])

# Detección de drivers (sin importar módulos pesados)
PYMSSQL_AVAILABLE = importlib.util.find_spec("pymssql") is not None
PYODBC_AVAILABLE = importlib.util.find_spec("pyodbc") is not None
SNOWFLAKE_AVAILABLE = importlib.util.find_spec("snowflake.connector") is not None


# ============================================================================
# COMPONENTES DE UI
# ============================================================================
def render_css() -> None:
    """Inyectar estilos CSS profesionales."""
    # Streamlit puede cachear módulos importados; recargamos para reflejar cambios de tema.
    try:
        import ajuste.css_styles as _css_styles
        importlib.reload(_css_styles)
        st.markdown(_css_styles.PROFESSIONAL_CSS, unsafe_allow_html=True)
    except Exception:
        st.markdown(PROFESSIONAL_CSS, unsafe_allow_html=True)


def render_header() -> None:
    """Renderizar cabecera principal de la aplicación."""
    git_sha = get_git_sha()
    st.markdown(f"""
    <div class="sf-header fade-in">
        <span class="sf-version">v9.1.0 · {git_sha}</span>
        <h1>❅ Snowflake Data Factory</h1>
        <p>pipeline_etl · vpn_local · lnd → stg → cns · 4_paises_latam</p>
        <div style="margin-top:0.9rem;">
            <span class="sf-badge sf-badge-cyan">LND → STG → CNS</span>
            <span class="sf-badge sf-badge-ok">SQL Server</span>
            <span class="sf-badge sf-badge-ok">Snowflake</span>
            <span class="sf-badge sf-badge-cyan">CHILE</span>
            <span class="sf-badge sf-badge-cyan">COLOMBIA</span>
            <span class="sf-badge sf-badge-cyan">ECUADOR</span>
            <span class="sf-badge sf-badge-cyan">PERU</span>
        </div>
    </div>
    """, unsafe_allow_html=True)


def render_sidebar(agent: ETLAgent) -> None:
    """Renderizar panel lateral con estado y controles de conectividad."""
    with st.sidebar:
        st.markdown(
            """
            <div class="sf-brand">
                <span class="sf-brand-icon">❅</span>
                <div class="sf-brand-label">Data Factory</div>
                <div class="sf-brand-sub">GENOMMA LAB &middot; LATAM</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown("---")

        st.caption("**PAÍS DE CONEXIÓN ACTIVO**")
        paises_disponibles = list(PAISES_CONFIG.keys())
        default_index = paises_disponibles.index("CHILE") if "CHILE" in paises_disponibles else 0
        
        st.selectbox(
            "País de Conexión",
            options=paises_disponibles,
            index=default_index,
            key="selected_pais",
            label_visibility="collapsed"
        )

        st.markdown("---")
        # Estado de drivers
        st.caption("**DRIVERS DISPONIBLES**")
        col_a, col_b = st.columns(2)
        with col_a:
            icon = "🟢" if PYMSSQL_AVAILABLE  else "🔴"
            st.caption(f"{icon} pymssql")
            icon = "🟢" if SNOWFLAKE_AVAILABLE else "🔴"
            st.caption(f"{icon} Snowflake")
        with col_b:
            icon = "🟢" if PYODBC_AVAILABLE else "🔴"
            st.caption(f"{icon} pyodbc")

        st.markdown("---")
        st.caption("**CONECTIVIDAD**")

        if st.button("Test Snowflake", use_container_width=True):
            with st.spinner("Probando Snowflake..."):
                res = agent.test_connection_snowflake()
            if res.success:
                st.success(f"🟢 {res.message}")
            else:
                st.error(f"🔴 {res.message}")

        if st.button("Test Permisos", use_container_width=True):
            with st.spinner("Verificando..."):
                ok, msg = agent.test_snowflake_permissions()
            if ok:
                st.success(f"🟢 {msg}")
            else:
                st.error(f"🔴 {msg}")

        if st.button("Test Todos SQL", use_container_width=True):
            with st.spinner("Probando todos los países..."):
                resultados = []
                for pais in PAISES_CONFIG:
                    r = agent.test_connection_mssql(pais)
                    icon = "🟢" if r.success else "🔴"
                    resultados.append(f"{icon} **{pais}**: {r.message}")
            st.markdown("\n\n".join(resultados))

        st.markdown("---")
        st.caption("**CALIDAD DE DATOS**")
        if st.button("Verificar Duplicados", use_container_width=True, key="btn_dup_check"):
            st.session_state["dup_check_visible"] = True

        _dup_last = st.session_state.get("dup_check_resultados")
        if _dup_last is not None:
            _total_dup   = sum(r.grupos_duplicados for r in _dup_last)
            _paises_insp = list(dict.fromkeys(r.pais for r in _dup_last))
            _lbl = ", ".join(_paises_insp[:2]) + ("..." if len(_paises_insp) > 2 else "")
            if _total_dup > 0:
                st.warning(f"⚠️ {_total_dup} grupos dup. ({_lbl})")
            else:
                st.success(f"✅ Sin dup. ({_lbl})")

        st.markdown("---")
        st.caption("**INVENTARIO**")
        st.metric("Tablas LND",    len(TABLAS_TECNICAS_LND))
        st.metric("Reportes CNS",  len(REPORTES_CONFIG))
        st.metric("Países",        len(PAISES_CONFIG))

        st.markdown("---")
        st.caption(
            "<div style='font-size:0.68rem; color:#4A6FA5; text-align:center;'>"
            "GENOMMA LAB · LATAM Data Platform<br>VPN Local Connection"
            "</div>",
            unsafe_allow_html=True,
        )


# ============================================================================
# TAB 1 — DESCARGA DE TABLAS (LND + STG)
# ============================================================================
def render_tab_descarga(agent: ETLAgent, dq: DQAgent) -> None:
    """/* ============================================================================
 * Función         : render_tab_descarga
 * Descripción  : Renderiza la pestaña de descarga (SQL Server → LND → STG) y
                  permite elegir modo de carga (inicial vs incremental) para
                  resolver la ventana temporal `months_back` desde config general.
 * Fecha            : 2026-02-27
 * Versión          : 9.1.4
 * Lenguaje        : Python 3.10+
 * Conexiones    : ETLAgent, DQAgent
 * Ingesta            : agent (ETLAgent), dq (DQAgent)
 * Devolución     : None (renderiza UI en Streamlit)
 * Uso                  : render_tab_descarga(agent, dq)
 * ============================================================================ */"""
    st.markdown("### Descarga de Tablas — SQL Server → LND → STG")
    st.caption(
        "Descarga las tablas técnicas desde cada SQL Server vía VPN "
        "y las carga primero en la capa LND y luego en STG."
    )

    # ── Modo de carga (inicial vs incremental) ───────────────────────────
    # Sin cambiar el flujo: solo parametriza la ventana temporal utilizada
    # por el filtro condicional (aplica únicamente si la tabla tiene fUsuarioReg).
    temporal_cfg = (getattr(agent, "config_descargas", {}) or {}).get("configuracion_temporal", {}) or {}
    try:
        carga_inicial_meses = int(temporal_cfg.get("carga_inicial_meses", 48))
    except Exception:
        carga_inicial_meses = 48
    try:
        carga_incremental_meses = int(temporal_cfg.get("carga_incremental_meses", 6))
    except Exception:
        carga_incremental_meses = 6

    es_inicial_default = bool(temporal_cfg.get("es_carga_inicial", False))
    tipo_carga = st.radio(
        "Tipo de carga",
        options=["Incremental", "Carga inicial"],
        index=1 if es_inicial_default else 0,
        horizontal=True,
        key="dl_tipo_carga",
    )
    es_carga_inicial = tipo_carga == "Carga inicial"
    months_back_sel = carga_inicial_meses if es_carga_inicial else carga_incremental_meses
    st.caption(
        f"Ventana temporal configurada: −{months_back_sel} meses "
        "(se aplica a tablas con columna de fecha configurada; ver config_descarga.json)."
    )

    # Mantener sincronía con config en memoria para llamadas que usen el default.
    try:
        if isinstance(getattr(agent, "config_descargas", None), dict):
            agent.config_descargas.setdefault("configuracion_temporal", {})["es_carga_inicial"] = es_carga_inicial
    except Exception:
        pass

    col1, col2 = st.columns([3, 1])
    with col1:
        paises_sel = st.multiselect(
            "Países a procesar",
            options=list(PAISES_CONFIG.keys()),
            default=["CHILE"],
            key="dl_paises",
        )
    with col2:
        st.markdown("<div style='margin-top:1.75rem;'></div>", unsafe_allow_html=True)
        _modo_prev  = st.session_state.get("dl_modo_tablas", "Todas las tablas")
        _tablas_prev = st.session_state.get("dl_tablas_sel", [])
        _btn_disabled = (
            not paises_sel
            or (_modo_prev == "Seleccionar manualmente" and not _tablas_prev)
        )
        btn = st.button(
            "Descargar Tablas",
            type="primary",
            use_container_width=True,
            disabled=_btn_disabled,
            key="btn_download",
        )

    # ── Selector de tablas: todas o subconjunto manual ────────────────────
    modo_tablas = st.radio(
        "Tablas a descargar",
        options=["Todas las tablas", "Seleccionar manualmente"],
        horizontal=True,
        key="dl_modo_tablas",
    )
    tablas_manuales: list[str] = []
    if modo_tablas == "Seleccionar manualmente":
        tablas_manuales = st.multiselect(
            "Selecciona las tablas a procesar",
            options=TABLAS_TECNICAS_LND,
            default=[],
            placeholder="Elige una o más tablas…",
            key="dl_tablas_sel",
        )
        if not tablas_manuales:
            st.info("ℹ️  Selecciona al menos una tabla para continuar.", icon="ℹ️")

    if not btn:
        return

    for pais in paises_sel:
        with st.expander(f"**{pais}** — Progreso ETL", expanded=True):
            with st.spinner("Verificando tablas en SQL Server..."):
                disponibles, faltantes = agent.verificar_tablas_disponibles(pais)

            col_ok, col_miss = st.columns(2)
            col_ok.metric("Tablas disponibles", len(disponibles))
            col_miss.metric("Tablas faltantes",  len(faltantes))

            if faltantes:
                with st.expander("Tablas no encontradas en SQL Server", expanded=False):
                    for t in faltantes:
                        st.warning(f"  {t}")

            if not disponibles:
                st.error("Sin tablas para descargar.")
                continue

            # ── Ordenar según plan de descarga (CATÁLOGO → MEDIA → GRANDE → MASIVA) ──
            disponibles_set = set(disponibles)
            orden_plan      = ORDEN_DESCARGA.get(pais, [])
            tablas_plan     = [t for t in orden_plan  if t in disponibles_set]
            tablas_extra    = [t for t in disponibles if t not in set(orden_plan)]
            tablas_ordenadas = tablas_plan + tablas_extra

            # ── Filtrar por selección manual si aplica ─────────────────────
            if modo_tablas == "Seleccionar manualmente":
                if not tablas_manuales:
                    st.warning("No se seleccionó ninguna tabla para este país. Omitido.")
                    continue
                sel_set      = set(tablas_manuales)
                tablas_ordenadas = [t for t in tablas_ordenadas if t in sel_set]
                no_disp = [t for t in tablas_manuales if t not in disponibles_set]
                if no_disp:
                    st.warning(
                        f"Las siguientes tablas no están disponibles en SQL Server "
                        f"para **{pais}** y fueron omitidas: {', '.join(no_disp)}"
                    )
                if not tablas_ordenadas:
                    st.error("Ninguna de las tablas seleccionadas está disponible en SQL Server.")
                    continue

            _TIER_LABEL   = {5_000: "CAT",  10_000: "MED", 20_000: "GRD", 50_000: "MAS"}
            _TIER_CSS     = {5_000: "tier-cat", 10_000: "tier-med", 20_000: "tier-grd", 50_000: "tier-mas"}

            # ── Contenedores de progreso ──
            st.markdown("---")
            col_prog_top_a, col_prog_top_b = st.columns([3, 1])
            with col_prog_top_a:
                st.write("**Progreso General**")
                overall_progress = st.progress(0.0)
                overall_rows_progress = st.progress(0.0)
            with col_prog_top_b:
                overall_status_text = st.empty()
                overall_rows_text = st.empty()

            st.markdown("---")
            status_table_header = st.empty()
            table_progress_bar = st.progress(0.0)
            table_status_text = st.empty()
            
            resultados_tabla = []

            # Agregados para progreso global (por filas, además de por tablas)
            overall_downloaded_rows = 0
            overall_expected_rows = 0

            for idx, tabla in enumerate(tablas_ordenadas):
                # Actualizar progreso general
                overall_pct = idx / len(tablas_ordenadas)
                overall_progress.progress(overall_pct)
                overall_status_text.markdown(
                    f"**{idx}/{len(tablas_ordenadas)}** tablas (**{overall_pct:.1%}**)")

                # Reset progreso por tabla al iniciar
                table_progress_bar.progress(0.0)
                table_status_text.markdown(
                    "<div style='font-size:0.85rem; color:#4A6FA5;'>Preparando descarga...</div>",
                    unsafe_allow_html=True,
                )

                chunk     = get_chunk_size(pais, tabla)
                tier      = _TIER_LABEL.get(chunk, f"{chunk:,}")
                tier_css  = _TIER_CSS.get(chunk, "tier-cat")
                
                status_table_header.markdown(
                    f"<div class='status-line'>"
                    f"<span class='tier {tier_css}'>{tier}</span> "
                    f"<span class='tabla-name'>Procesando: <b>{tabla}</b></span>"
                    f"</div>",
                    unsafe_allow_html=True,
                )

                # Callback de progreso por tabla (y agregado global por filas)
                last_current = 0
                counted_expected = False

                def per_table_callback(current, total):
                    nonlocal last_current, overall_downloaded_rows, overall_expected_rows, counted_expected

                    # Agregar delta de filas descargadas al total global
                    try:
                        delta = int(current) - int(last_current)
                    except Exception:
                        delta = 0
                    if delta > 0:
                        overall_downloaded_rows += delta
                    last_current = current

                    # Agregar total esperado de la tabla al total global una sola vez
                    if (not counted_expected) and isinstance(total, (int, float)) and total > 0:
                        overall_expected_rows += int(total)
                        counted_expected = True

                    # UI por tabla
                    if isinstance(total, (int, float)) and total > 0:
                        pct = min(float(current) / float(total), 1.0)
                        table_progress_bar.progress(pct)
                        remaining = max(int(total) - int(current), 0)
                        table_status_text.markdown(
                            "<div style='font-size:0.85rem; color:#4A6FA5;'>"
                            f"<b>Filas esperadas:</b> {int(total):,} &nbsp;|&nbsp; "
                            f"<b>Descargadas:</b> {int(current):,} &nbsp;|&nbsp; "
                            f"<b>Restantes:</b> {remaining:,} &nbsp;|&nbsp; "
                            f"<b>Avance:</b> {pct:.1%}"
                            "</div>",
                            unsafe_allow_html=True,
                        )
                    else:
                        table_status_text.markdown(
                            "<div style='font-size:0.85rem; color:#4A6FA5;'>"
                            f"<b>Descargadas:</b> {int(current):,} filas (total esperado no disponible)"
                            "</div>",
                            unsafe_allow_html=True,
                        )

                    # UI global por filas (cuando exista total esperado acumulado)
                    if overall_expected_rows > 0:
                        overall_rows_pct = min(overall_downloaded_rows / overall_expected_rows, 1.0)
                        overall_rows_progress.progress(float(overall_rows_pct))
                        overall_rows_text.markdown(
                            f"**{overall_downloaded_rows:,}/{overall_expected_rows:,}** filas (**{overall_rows_pct:.1%}**)")
                    else:
                        overall_rows_progress.progress(0.0)
                        overall_rows_text.markdown(f"**{overall_downloaded_rows:,}** filas descargadas")

                # Streaming: chunk según plan (fUsuarioReg → filtro -6 meses automático)
                result = agent.download_and_load_table(
                    pais,
                    tabla,
                    chunk_size=chunk,
                    sample_rows=10_000,
                    months_back=months_back_sel,
                    progress_callback=per_table_callback,
                )

                if not result.success:
                    st.error(f"**{tabla}** `[{tier}]`: {result.error}")
                    resultados_tabla.append({
                        "tabla": tabla, "tier": tier, "chunk": chunk,
                        "estado": "ERROR", "filas": 0,
                    })
                    continue

                meta = result.meta or {}
                stg_ok = bool(meta.get("stg_ok", True))
                expected_total = meta.get("expected_total")
                elapsed = meta.get("elapsed_seconds")
                rss_before = meta.get("rss_mb_before")
                rss_after = meta.get("rss_mb_after")
                filtro_fecha  = meta.get("filtro_fecha", False)
                fecha_desde   = meta.get("fecha_desde", "")
                filtro_columna = meta.get("filtro_columna", "")

                estado = "LND+STG" if stg_ok else "LND (STG error)"
                extra = []
                if isinstance(elapsed, (int, float)):
                    extra.append(f"{elapsed:.1f}s")
                if isinstance(rss_before, (int, float)) and isinstance(rss_after, (int, float)):
                    extra.append(f"RAM {rss_before:.0f}→{rss_after:.0f} MB")
                if filtro_fecha and fecha_desde:
                    mb = meta.get("months_back", 6)
                    colf = filtro_columna or "columna_fecha"
                    extra.append(f"📅 {colf} ≥ {fecha_desde} (−{mb} meses)")
                if isinstance(expected_total, (int, float)) and expected_total > 0:
                    extra.append(f"🎯 Esperadas {int(expected_total):,}")
                extra_txt = (" · " + " · ".join(extra)) if extra else ""

                if result.error and not stg_ok:
                    st.warning(f"**{tabla}**: {result.rows:,} filas — {estado} · {result.error}{extra_txt}")
                else:
                    st.success(f"**{tabla}**: {result.rows:,} filas — {estado}{extra_txt}")

                # Aviso inmediato: cambios detectados en incremental (preserva histórico, refresca ventana)
                if (not bool(meta.get("es_carga_inicial", False))) and bool(meta.get("incremental_change_detected", False)):
                    det = meta.get("incremental_change_details") or {}
                    pre_cnt = det.get("pre_cnt")
                    delta_cnt = det.get("delta_cnt")
                    fecha_desde = det.get("fecha_desde") or meta.get("fecha_desde")
                    st.warning(
                        f"Se detectaron modificaciones en la ventana incremental desde {fecha_desde} "
                        f"para **{tabla}** (pre={pre_cnt}, delta={delta_cnt}). "
                        "Se registró una novedad tipo `CAMBIO_INCREMENTAL_CNS` (ver pestaña Auditoría de Novedades)."
                    )

                resultados_tabla.append({
                    "tabla": tabla,
                    "tier":  _TIER_LABEL.get(chunk, "?"),
                    "chunk": chunk,
                    "estado": estado,
                    "filas": result.rows,
                })

                sample_df = result.dataframe if result.dataframe is not None else pd.DataFrame()
                with st.expander(f"Vista previa (muestra) — {tabla}", expanded=False):
                    cols_preview, cols_dq = st.columns([3, 1])
                    with cols_preview:
                        st.dataframe(sample_df.head(10), use_container_width=True)
                    with cols_dq:
                        st.caption("DQ calculado sobre muestra (hasta 10k filas).")
                        rpt = dq.generate_dq_report(sample_df)
                        st.markdown(
                            f"<div class='sf-card' style='font-size:0.78rem;'>"
                            f"{dq.summary_html(rpt)}</div>",
                            unsafe_allow_html=True,
                        )

            overall_progress.progress(1.0)
            overall_status_text.markdown("**Finalizado**")
            status_table_header.empty()
            table_progress_bar.empty()
            table_status_text.empty()

            if resultados_tabla:
                st.markdown("#### Resumen")
                df_res = pd.DataFrame(resultados_tabla)
                st.dataframe(
                    df_res.style.map(
                        lambda v: "color: #34D399" if "LND+STG" in str(v)
                        else ("color: #FBBF24" if "LND (" in str(v) else "color: #F87171"),
                        subset=["estado"],
                    ),
                    column_config={
                        "chunk":  st.column_config.NumberColumn("chunk_size", format="%d"),
                        "filas":  st.column_config.NumberColumn("filas",      format="%d"),
                    },
                    use_container_width=True,
                )


# ============================================================================
# TAB 2 — REPORTES (CNS)
# ============================================================================
def render_tab_reportes(agent: ETLAgent, dq: DQAgent) -> None:
    """/* ============================================================================
 * Función         : render_tab_reportes
 * Descripción  : Renderiza la pestaña de Reportes CNS ejecutando únicamente
                  Stored Procedures en Snowflake (CALL) y leyendo resultados
                  desde tablas destino en DEV_CNS_{PAIS}.FACTURACION.
 * Fecha             : 2026-02-27
 * Versión          : 1.0.4
 * Lenguaje       : Python 3.10+
 * Conexiones    : Snowflake
 * Ingesta            : agent (ETLAgent), dq (DQAgent)
 * Devolución     : None
 * Uso                : render_tab_reportes(agent, dq)
 * ============================================================================ */"""
    st.markdown("### Reportes — Capa CNS")
    st.info(
        "Modo Snowflake-only: ejecuta Stored Procedures en Snowflake (sin VPN / sin SQL Server / sin Snowpark). "
        "Los SPs se resuelven desde STG (DEV_STG.GNM_{pais}) y la salida se lee desde DEV_CNS_{pais}.FACTURACION. "
        "Las tablas fuente deben existir (según configuración); si aplican a LND, ejecutar **Descarga de Tablas** primero.",
        icon="ℹ️",
    )

    if not SNOWFLAKE_AVAILABLE:
        st.error("❌ Driver Snowflake no disponible en este entorno.")
        return

    # Recargar configuración en caliente para reflejar cambios en JSON sin reinicio.
    _config_live = cargar_configuraciones()
    reportes_config_live = _config_live.get("reportes_config", {}) or {}
    paises_config_live = _config_live.get("paises_config", {}) or PAISES_CONFIG

    col1, col2 = st.columns([2, 3])
    with col1:
        paises_sel = st.multiselect(
            "Países",
            options=list(paises_config_live.keys()),
            default=["CHILE"],
            key="rpt_paises",
        )
    with col2:
        reportes_opciones = [
            nombre
            for nombre, cfg in (reportes_config_live or {}).items()
            if not (isinstance(cfg, dict) and cfg.get("enabled") is False)
        ]

        if not reportes_opciones:
            st.info("No hay reportes habilitados en la configuración.")
            return

        reporte_sel = st.selectbox(
            "Reporte",
            options=reportes_opciones,
            key="rpt_select",
        )

    # Validación: verificar que se haya seleccionado un reporte
    if not reporte_sel or reporte_sel not in reportes_config_live:
        st.error("⚠️ Por favor selecciona un reporte válido.")
        if not reportes_config_live:
            st.error("❌ No hay reportes configurados en `config/reportes_config.json`")
        return

    cfg    = reportes_config_live[reporte_sel]
    params = None

    if isinstance(cfg, dict) and cfg.get("enabled") is False:
        st.warning("Este reporte está deshabilitado y no se puede ejecutar.")
        return

    if cfg.get("date", False):
        st.markdown("#### Parámetros de fecha")
        cf1, cf2 = st.columns(2)
        with cf1:
            f_ini = st.date_input(
                "Fecha inicio",
                value=date.today() - timedelta(days=365),
                key=f"fi_{reporte_sel}",
            )
        with cf2:
            f_fin = st.date_input(
                "Fecha fin",
                value=date.today(),
                key=f"ff_{reporte_sel}",
            )
        params = [f_ini.strftime("%Y-%m-%d"), f_fin.strftime("%Y-%m-%d")]
        st.caption(f"Rango: **{f_ini}** → **{f_fin}**")

    # ── Selector de modo EAN (solo para "Listar Productos Detallado") ──────────
    if reporte_sel == "📦 Listar Productos Detallado":
        st.markdown("#### Modo de resolución EAN")
        _ean_opciones = [
            "🔓 Multipropósito  (EAN12 → EAN14 → GLOBAL)",
            "🔒 Estricto  (solo EAN12)",
        ]
        _ean_sel = st.radio(
            "Modo EAN",
            options=_ean_opciones,
            index=0,
            key="rpt_ean_mode_radio",
            horizontal=True,
            help=(
                "**Multipropósito**: usa EAN12 primero; si no existe, cae a EAN14 y luego a GLOBAL. "
                "Maximiza la cobertura de EAN.\n\n"
                "**Estricto**: solo acepta registros con CEQUIVALENCIA = 'EAN12'. "
                "Equivale al comportamiento del SP original de cada país."
            ),
        )
        st.session_state["rpt_ean_mode"] = (
            "estricto" if "Estricto" in _ean_sel else "multiproposito"
        )
    else:
        # Para otros reportes no aplica; limpiar por si acaso
        st.session_state["rpt_ean_mode"] = "multiproposito"

    _, btnc2 = st.columns([5, 1])
    with btnc2:
        btn_exec = st.button(
            "Ejecutar",
            type="primary",
            use_container_width=True,
            disabled=not paises_sel,
            key="btn_exec_rpt",
        )

    if not btn_exec:
        return

    for pais in paises_sel:
        st.markdown(f"#### Resultado — **{pais}**")

        # Validar tablas LND (comparación case-insensitive)
        lnd_estado = agent.verificar_tablas_en_lnd(pais)
        lnd_estado_upper = {k.upper(): v for k, v in lnd_estado.items()}
        faltantes  = [t for t in cfg.get("required_tables", []) if not lnd_estado_upper.get(t.upper(), False)]
        if faltantes:
            st.error(f"Tablas faltantes en LND: `{'`, `'.join(faltantes)}`")
            st.caption("Solución: ejecutar descarga de tablas (Tab 1) primero.")
            continue

        # Ejecutar según modo seleccionado
        with st.spinner(f"Ejecutando '{reporte_sel}' para {pais}..."):
            st.caption("🧊 Ejecutando Stored Procedure en Snowflake...")
            try:
                result = agent.execute_report_snowflake_sp(pais, reporte_sel, params)
            except Exception as exc:
                logger.error("execute_report_snowflake_sp falló: %s", exc, exc_info=True)
                st.error(f"Error inesperado ejecutando reporte: {exc}")
                continue

        if not result.success or result.dataframe is None:
            st.error(f"Error: {result.error}")
            continue

        st.success(f"**{result.rows:,} filas** obtenidas")

        meta = result.meta or {}
        if meta.get("sp") and meta.get("table"):
            st.caption(f"SP: `{meta.get('sp')}` · Tabla: `{meta.get('table')}`")
        if meta.get("sp_return"):
            st.caption(f"Retorno SP: `{meta.get('sp_return')}`")

        # Vista previa
        with st.expander("Vista previa (50 filas)", expanded=True):
            st.dataframe(result.dataframe.head(50), use_container_width=True)

        # Calidad de datos
        with st.expander("Reporte de calidad de datos", expanded=False):
            rpt_dq = dq.generate_dq_report(result.dataframe)
            col_a, col_b = st.columns([1, 2])
            with col_a:
                st.metric("Total filas",    f"{rpt_dq['total_filas']:,}")
                st.metric("Total columnas", rpt_dq["total_columnas"])
            with col_b:
                st.json(rpt_dq)

        # Exportar
        with st.expander("Exportar resultado", expanded=False):
            csv_bytes = result.dataframe.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
            safe_name = re.sub(r"[^\w]", "_", reporte_sel[:40])
            st.download_button(
                label="Descargar CSV",
                data=csv_bytes,
                file_name=f"{safe_name}_{pais}_{date.today().strftime('%Y%m%d')}.csv",
                mime="text/csv",
                key=f"dl_{reporte_sel}_{pais}",
            )


# ============================================================================
# TAB 3 — NOVEDADES / AUDITORÍA
# ============================================================================
def render_tab_novedades(novedades_agent: NovedadesAgent) -> None:
    """Renderizar pestaña de auditoría de novedades."""
    st.markdown("### Auditoría de Novedades")
    st.caption("Registro de anomalías, errores y eventos ETL almacenados en Snowflake.")

    col1, col2 = st.columns([2, 1])
    with col1:
        pais_sel = st.selectbox("País", options=list(PAISES_CONFIG.keys()), key="nov_pais")
    with col2:
        st.markdown("<div style='margin-top:1.75rem;'></div>", unsafe_allow_html=True)
        btn = st.button("Cargar Novedades", use_container_width=True, key="btn_novedades")

    if not btn:
        return

    with st.spinner("Consultando Snowflake..."):
        resumen   = novedades_agent.obtener_resumen_novedades(pais_sel)
        novedades = novedades_agent.obtener_novedades(
            pais_sel,
            datetime.now() - timedelta(days=30),
            datetime.now(),
        )

    st.markdown("#### Resumen por tipo (todos los períodos)")
    if resumen is not None and not resumen.empty:
        st.dataframe(resumen, use_container_width=True)
    else:
        st.info("No hay novedades registradas para este país.")

    st.markdown("#### Detalle — últimos 30 días")
    if novedades is not None and not novedades.empty:
        st.dataframe(novedades, use_container_width=True)
        csv = novedades.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
        st.download_button(
            "Exportar CSV",
            data=csv,
            file_name=f"novedades_{pais_sel}_{date.today().strftime('%Y%m%d')}.csv",
            mime="text/csv",
            key="dl_novedades",
        )
    else:
        st.info("Sin novedades en los últimos 30 días.")


# ============================================================================
# TAB 4 — DIAGNÓSTICO MULTI-PAÍS
# ============================================================================
def render_tab_diagnostico(agent: ETLAgent) -> None:
    """Renderizar pestaña de diagnóstico completo de schemas y permisos."""
    st.markdown("### Diagnóstico — Schemas y Conectividad Multi-País")
    st.caption(
        "Verifica la existencia de schemas LND, STG y CNS en Snowflake "
        "y prueba la conectividad SQL Server para cada país."
    )

    col1, col2 = st.columns([3, 1])
    with col1:
        paises_diag = st.multiselect(
            "Países a diagnosticar",
            options=list(PAISES_CONFIG.keys()),
            default=list(PAISES_CONFIG.keys()),
            key="diag_paises",
        )
    with col2:
        st.markdown("<div style='margin-top:1.75rem;'></div>", unsafe_allow_html=True)
        btn_diag = st.button("Ejecutar Diagnóstico", type="primary", use_container_width=True, key="btn_diag")

    if not btn_diag or not paises_diag:
        return

    resultados = []
    with st.spinner("Ejecutando diagnóstico..."):
        for pais in paises_diag:
            # SQL Server
            r_sql = agent.test_connection_mssql(pais)
            # Schemas Snowflake
            ok_lnd, msg_lnd = agent.verificar_snowflake_schema(pais, "lnd")
            ok_stg, msg_stg = agent.verificar_snowflake_schema(pais, "stg")
            ok_cns, msg_cns = agent.verificar_snowflake_schema(pais, "cns")
            resultados.append({
                "País":        pais,
                "SQL Server":  "OK" if r_sql.success else "FALLO",
                "LND Schema":  "OK" if ok_lnd else "FALLO",
                "STG Schema":  "OK" if ok_stg else "FALLO",
                "CNS Schema":  "OK" if ok_cns else "FALLO",
                "Detalle SQL": r_sql.message,
                "Detalle LND": msg_lnd,
                "Detalle STG": msg_stg,
                "Detalle CNS": msg_cns,
            })

    df_diag = pd.DataFrame(resultados)

    def color_status(val: str) -> str:
        if val == "OK":
            return "color: #34D399; font-weight: 600"
        if val == "FALLO":
            return "color: #F87171; font-weight: 600"
        return ""

    status_cols = ["SQL Server", "LND Schema", "STG Schema", "CNS Schema"]
    st.dataframe(
        df_diag.style.map(color_status, subset=status_cols),
        use_container_width=True,
    )

    st.markdown("#### Detalle por país")
    for _, row in df_diag.iterrows():
        with st.expander(f"**{row['País']}**", expanded=False):
            for campo, det in [
                ("SQL Server", row["Detalle SQL"]),
                ("LND",        row["Detalle LND"]),
                ("STG",        row["Detalle STG"]),
                ("CNS",        row["Detalle CNS"]),
            ]:
                st.caption(f"**{campo}**: {det}")


# ============================================================================
# Archivo         : ui_components.py  (sección añadida)
# Función         : render_duplicate_check
# Descripción     : Panel independiente de verificación de duplicados.
#                   Se activa desde el botón del sidebar y se renderiza
#                   en el área principal, debajo de los 4 tabs.
# Fecha           : 2026-03-10
# Versión         : 1.0.0
# ============================================================================

def render_duplicate_check() -> None:
    """
    Panel independiente de verificación de duplicados.
    Lee PAISES_CONFIG para el multiselect de países.
    Usa DuplicateCheckAgent (conexión fresca por país — AGENTS.MD §7.3).
    Guarda resultados en DQ_DUPLICADOS_LOG en el CNS de cada país verificado.
    No modifica ninguna lógica existente de la aplicación.
    """
    st.markdown("---")
    col_titulo, col_cerrar = st.columns([9, 1])
    with col_titulo:
        st.markdown("### Verificador de Duplicados")
    with col_cerrar:
        if st.button("✕ Cerrar", key="dup_close"):
            st.session_state["dup_check_visible"] = False
            st.session_state.pop("dup_check_resultados", None)
            st.session_state.pop("dup_check_paises_insp", None)
            st.rerun()

    st.caption(
        "Detecta registros duplicados en los esquemas seleccionados. "
        "Los resultados se guardan en **DQ\\_DUPLICADOS\\_LOG** "
        "en el esquema CNS de cada país."
    )

    paises_disponibles = list(PAISES_CONFIG.keys())

    col_p, col_c, col_m = st.columns([3, 2, 2])
    with col_p:
        paises_sel = st.multiselect(
            "Países a verificar",
            options=paises_disponibles,
            default=paises_disponibles,
            key="dup_paises_sel",
        )
    with col_c:
        capas_sel = st.multiselect(
            "Capas",
            options=["LND", "STG", "CNS"],
            default=["LND", "STG", "CNS"],
            key="dup_capas_sel",
        )
    with col_m:
        modo_radio = st.radio(
            "Modo de comparación",
            options=["Clave de negocio", "Fila completa"],
            index=0,
            key="dup_modo_radio",
            horizontal=True,
        )
    modo = "business_key" if modo_radio == "Clave de negocio" else "full_row"

    if not paises_sel:
        st.warning("Selecciona al menos un país.")
        return
    if not capas_sel:
        st.warning("Selecciona al menos una capa.")
        return

    ejecutar = st.button(
        "Ejecutar Verificación",
        type="primary",
        key="dup_ejecutar",
    )

    if ejecutar:
        n_paises  = len(paises_sel)
        pais_idx  = [0]
        progress  = st.progress(0, text="Iniciando verificación...")
        status_tx = st.empty()

        def _cb(pais: str, capa: str, tabla: str, i: int, n: int) -> None:
            pct = (pais_idx[0] + (i + 1) / max(n, 1)) / max(n_paises, 1)
            progress.progress(
                min(0.99, pct),
                text=f"🔍 {pais} · {capa} · {tabla}  ({i + 1}/{n})",
            )
            status_tx.caption(f"Verificando: **{pais}** · {capa} · `{tabla}`")

        ag = DuplicateCheckAgent()
        resultados: list = []

        for pais in paises_sel:
            r = ag.verificar_paises(
                paises=[pais],
                capas=capas_sel,
                modo=modo,
                progress_callback=_cb,
            )
            resultados.extend(r)
            pais_idx[0] += 1

        progress.progress(1.0, text="Verificación completada.")
        status_tx.empty()

        st.session_state["dup_check_resultados"]  = resultados
        st.session_state["dup_check_paises_insp"] = paises_sel
        st.rerun()

    # ── Mostrar resultados almacenados en session_state ───────────────────────
    resultados = st.session_state.get("dup_check_resultados")
    if resultados is None:
        return

    total_tablas   = len(resultados)
    tablas_con_dup = sum(1 for r in resultados if r.tiene_duplicados)
    tablas_con_err = sum(1 for r in resultados if r.error_msg)
    total_grupos   = sum(r.grupos_duplicados for r in resultados)

    col_m1, col_m2, col_m3, col_m4 = st.columns(4)
    col_m1.metric("Tablas verificadas",    total_tablas)
    col_m2.metric(
        "Con duplicados", tablas_con_dup,
        delta=str(tablas_con_dup) if tablas_con_dup else None,
        delta_color="inverse",
    )
    col_m3.metric(
        "Grupos duplicados", total_grupos,
        delta=str(total_grupos) if total_grupos else None,
        delta_color="inverse",
    )
    col_m4.metric(
        "Con error", tablas_con_err,
        delta=str(tablas_con_err) if tablas_con_err else None,
        delta_color="inverse",
    )

    # ── Tabla resumen ─────────────────────────────────────────────────────────
    filas = [
        {
            "País":           r.pais,
            "Capa":           r.capa,
            "Tabla":          r.tabla,
            "Total Filas":    r.total_filas,
            "Grupos Dup.":    r.grupos_duplicados,
            "Filas Dup.":     r.filas_duplicadas,
            "% Dup.":         r.pct_duplicados,
            "Columnas Clave": r.columnas_clave,
            "Modo":           r.modo_verificacion,
            "Estado":         (
                "PROBLEMA" if r.tiene_duplicados
                else ("ERROR" if r.error_msg else "OK")
            ),
            "Error":          r.error_msg,
            "Fecha Insp.":    r.fecha_inspeccion,
        }
        for r in resultados
    ]
    df_res = pd.DataFrame(filas)

    st.markdown("#### Resultados")
    st.dataframe(df_res, use_container_width=True, height=360)

    # ── Exportar CSV ──────────────────────────────────────────────────────────
    from datetime import datetime as _dt_dup
    _ts   = _dt_dup.now().strftime("%Y%m%d_%H%M%S")
    _pais = "_".join(st.session_state.get("dup_check_paises_insp", ["todos"]))
    st.download_button(
        label="Exportar CSV",
        data=df_res.to_csv(index=False).encode("utf-8"),
        file_name=f"duplicados_{_pais}_{_ts}.csv",
        mime="text/csv",
        key="dup_export_csv",
    )

    # ── Detalle de tablas con duplicados (expanders) ──────────────────────────
    con_dup = [r for r in resultados if r.tiene_duplicados]
    if con_dup:
        st.markdown("#### Tablas con duplicados detectados")
        for r in con_dup:
            with st.expander(
                f"⚠️  {r.pais} · {r.capa} · {r.tabla} "
                f"— {r.grupos_duplicados} grupos / {r.filas_duplicadas} filas "
                f"({r.pct_duplicados:.2f}%)",
                expanded=False,
            ):
                st.caption(f"**Columnas clave:** `{r.columnas_clave}`")
                st.caption(f"**Modo:** `{r.modo_verificacion}`")
                st.caption(
                    f"**Ubicación:** `{r.database_sf}.{r.schema_sf}.{r.tabla}`"
                )
                st.caption(f"**Inspección:** `{r.fecha_inspeccion}`")
                st.code(
                    f'SELECT *, COUNT(*) AS CNT\n'
                    f'FROM "{r.database_sf}"."{r.schema_sf}"."{r.tabla}"\n'
                    f'GROUP BY {r.columnas_clave}\n'
                    f'HAVING COUNT(*) > 1\n'
                    f'ORDER BY CNT DESC\n'
                    f'LIMIT 200;',
                    language="sql",
                )
    else:
        st.success("Sin duplicados detectados en las tablas verificadas.")

    # ── Nota sobre persistencia en Snowflake ─────────────────────────────────
    paises_guardados = list(dict.fromkeys(r.pais for r in resultados))
    st.info(
        f"Resultados guardados en Snowflake: tabla **DQ\\_DUPLICADOS\\_LOG** "
        f"en el esquema CNS de: **{', '.join(paises_guardados)}**\n\n"
        f"ID de inspección: `{resultados[0].inspeccion_id if resultados else 'N/A'}`"
    )
