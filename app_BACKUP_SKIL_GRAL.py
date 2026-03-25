# ============================================================================
# Archivo         : app.py
# Descripción     : Snowflake Data Factory - ETL Completo LND → STG → CNS
#                   Versión REFACTORIZADA: modularizado en config/ y ajuste/
#                   Snowpark con catálogos embebidos (solo 5 tablas disponibles)
# Autor           : Oscar Fontana 
# Fecha           : 2026-02-20
# Versión         : 8.2.1-SNOWPARK-SIMPLIFIED
# Lenguaje        : Python 3.10+
# Uso             : streamlit run app.py
# ============================================================================
"""
╭──────────────────────────────────────────────────────────────────────────╮
│  SNOWFLAKE DATA FACTORY v8.2.1-SNOWPARK-SIMPLIFIED                       │
│  ARQUITECTURA MODULAR — config/ + ajuste/                                │
├──────────────────────────────────────────────────────────────────────────┤
│  CORRECCIONES CRÍTICAS v8.2.1                                             │
├──────────────────────────────────────────────────────────────────────────┤
│  ✓ Análisis de disponibilidad: Solo 5 de 14 tablas existen en SF       │
│  ✓ Eliminados JOINs con tablas inexistentes (MAEGC_CFESTADO, etc.)      │
│  ✓ Catálogos embebidos para estados, tipos doc, conceptos                │
│  ✓ Restaurado uso de EDOCUMENTOVTACAB (columna SÍ existe en SF)          │
│  ✓ Restaurado uso de CESTADO desde tabla CAB (columna SÍ existe)         │
│  ✓ Reporte funcional usando: CAB+DET+RM00101+RM00201+PRODUCTOEQUIV      │
├──────────────────────────────────────────────────────────────────────────┤
│  FUNCIONALIDAD v8.2.0 PREVIA MANTENIDA                                    │
├──────────────────────────────────────────────────────────────────────────┤
│  ✓ Reporte Ventas Snowpark con lógica stored procedure                   │
│  ✓ Procesamiento 100% en Snowflake (cero transferencia SQL→Python)     │
│  ✓ Cálculos de signos: Devoluciones (DV) x -1                            │
│  ✓ Performance: 10-100x más rápido vs SQL Server tradicional           │
│  ✓ Modo dual: Checkbox Python (Snowpark) vs SQL Server (VPN)            │
│  ✓ Cabeceras AGENTS.MD compliant con documentación extendida             │
├──────────────────────────────────────────────────────────────────────────┤
│  MEJORAS v8.1.0 PREVIAS MANTENIDAS                                        │
├──────────────────────────────────────────────────────────────────────────┤
│  ✓ Script refactorizado: 2633 → ~150 líneas (94% reducción)             │
│  ✓ Configuraciones extraídas a JSON en carpeta config/                  │
│  ✓ Funciones helpers modulares en ajuste/helpers.py                     │
│  ✓ Agentes ETL/DQ/Novedades en ajuste/agents.py                        │
│  ✓ UI components aislados en ajuste/ui_components.py                   │
│  ✓ CSS profesional en ajuste/css_styles.py                             │
│  ✓ Mantenibilidad mejorada: código organizado en módulos lógicos       │
│  ✓ Imports limpios: from ajuste import *                                │
│  ✓ Cumple con AGENTS.MD § refactorización y modularización             │
╰──────────────────────────────────────────────────────────────────────────╯
"""
from __future__ import annotations

import sys
import logging
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

# ============================================================================
# CARGA DE VARIABLES DE ENTORNO
# ============================================================================
load_dotenv()

# ============================================================================
# CONFIGURACIÓN DE RUTAS
# ============================================================================
BASE_DIR = Path(__file__).parent

# ============================================================================
# CONFIGURACIÓN DE LOGGING ESTRUCTURADO
# ============================================================================
logging.basicConfig(
    level=logging.INFO,
    format='{"ts": "%(asctime)s", "lvl": "%(levelname)s", "mod": "%(name)s", "msg": "%(message)s"}',
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("snowflake_factory")

# ============================================================================
# IMPORTACIONES DE MÓDULOS AJUSTE/
# ============================================================================
try:
    from ajuste import (
        # Agentes
        ETLAgent,
        DQAgent,
        NovedadesAgent,
        ConnectionAgent,
        # UI Components
        render_css,
        render_header,
        render_sidebar,
        render_tab_descarga,
        render_tab_reportes,
        render_tab_novedades,
        render_tab_diagnostico,
    )
except ImportError as exc:
    logger.error(f"Error importando módulos ajuste: {exc}")
    st.error(f"⚠️ Error de configuración: {exc}")
    sys.exit(1)

# Imports condicionales para verificación de drivers disponibles
try:
    import snowflake.connector
    SNOWFLAKE_AVAILABLE = True
except ImportError:
    SNOWFLAKE_AVAILABLE = False
    logger.warning("snowflake-connector-python no instalado")


# ============================================================================
# PUNTO DE ENTRADA PRINCIPAL
# ============================================================================
def main() -> None:
    """
    Función principal: configura Streamlit, gestiona sesión y renderiza UI.
    
    ============================================================================
    Función         : main
    Descripción     : Entry point de la aplicación Streamlit. Inicializa la
                      configuración de la página, establece conexión singleton
                      a Snowflake, instancia agentes y renderiza los componentes
                      de la interfaz de usuario (sidebar + 4 tabs).
    Fecha           : 2026-02-20
    Versión          : 8.2.0-SNOWPARK-ADVANCED
    Lenguaje        : Python 3.10+
    Conexiones      : Snowflake (singleton en st.session_state), SQL Server (VPN)
    Ingesta         : None
    Devolución      : None (renderiza UI en Streamlit)
    Uso             : Ejecutar: streamlit run app.py
    ============================================================================
    """
    # ── Configuración de página ────────────────────────────────────────────
    st.set_page_config(
        page_title="Snowflake Data Factory",
        page_icon="❄️",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    
    # ── Renderizado de CSS y header ────────────────────────────────────────
    render_css()
    render_header()

    # ── Conexión Snowflake vía session_state (singleton, sin reconexión) ──
    if "sf_conn" not in st.session_state:
        st.session_state["sf_conn"]     = None
        st.session_state["sf_conn_err"] = None
        if SNOWFLAKE_AVAILABLE:
            conn, err = ConnectionAgent.connect_snowflake("CHILE")
            st.session_state["sf_conn"]     = conn
            st.session_state["sf_conn_err"] = err
        else:
            st.session_state["sf_conn_err"] = "snowflake-connector-python no instalado"

    snowflake_conn = st.session_state.get("sf_conn")
    sf_err         = st.session_state.get("sf_conn_err")

    if sf_err:
        st.warning(
            f"Snowflake no disponible: {sf_err} — modo SQL Server únicamente.",
            icon="⚠️"
        )

    # ── Instanciar agentes ──────────────────────────────────────────────────
    agent          = ETLAgent(snowflake_conn)
    dq             = DQAgent()
    novedades_ag   = NovedadesAgent(snowflake_conn)

    # ── Sidebar ─────────────────────────────────────────────────────────────
    render_sidebar(agent)

    # ── Tabs ────────────────────────────────────────────────────────────────
    tab1, tab2, tab3, tab4 = st.tabs([
        "Descarga de Tablas",
        "Reportes CNS",
        "Novedades",
        "Diagnóstico",
    ])

    with tab1:
        render_tab_descarga(agent, dq)

    with tab2:
        render_tab_reportes(agent, dq)

    with tab3:
        render_tab_novedades(novedades_ag)

    with tab4:
        render_tab_diagnostico(agent)

    # ── Footer ──────────────────────────────────────────────────────────────
    st.markdown(
        "<div class='sf-footer'>"
        "❄ &nbsp; snowflake_data_factory &nbsp;·&nbsp; v9.0.0 &nbsp;·&nbsp; 2026-02-25"
        " &nbsp;·&nbsp; GENOMMA LAB LATAM &nbsp;·&nbsp; lnd → stg → cns &nbsp;·&nbsp; 4 países"
        "</div>",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
