"""
/* ============================================================================
 * Archivo         : streamlit_colombia_viewer.py
 * Descripción  : Aplicación Streamlit para visualizar tablas de SQL Server Colombia.
 * Autor             : Usuario
 * Fecha             : 2026-03-16
 * Versión          : 1.1.0
 * Lenguaje       : Python 3.10+
 * Uso                : streamlit run streamlit_colombia_viewer.py
 * ============================================================================ */
"""

import streamlit as st
import pandas as pd
import pyodbc
import os
from dotenv import load_dotenv
import ast

# Configuración de la página
st.set_page_config(page_title="Visor de Tablas Colombia - SQL Server", layout="wide")

def get_colombia_config():
    """
/* ============================================================================
 * Función         : get_colombia_config
 * Descripción  : Extrae la configuración de Colombia de la variable SERVERS_CONFIG en .env
 * Fecha            : 2026-03-16
 * Versión          : 1.1.0
 * Lenguaje        : Python 3.10+
 * Ingesta            : None
 * Devolución     : dict con credenciales
 * Uso                  : config = get_colombia_config()
 * ============================================================================ */
    """
    load_dotenv()
    servers_config_str = os.getenv("SERVERS_CONFIG")
    if not servers_config_str:
        return {
            'server': r'IBMSQLN1\DynamicsColombia',
            'database': 'GPCOP',
            'user': os.getenv('MSSQL_COLOMBIA_USER', 'rdgp'),
            'password': os.getenv('MSSQL_COLOMBIA_PASSWORD', 'P3muGP@386x')
        }
    
    try:
        config_all = ast.literal_eval(servers_config_str.strip())
        return config_all.get('COLOMBIA')
    except Exception as e:
        st.error(f"Error parseando SERVERS_CONFIG: {e}")
        return {
            'server': r'IBMSQLN1\DynamicsColombia',
            'database': 'GPCOP',
            'user': os.getenv('MSSQL_COLOMBIA_USER', 'rdgp'),
            'password': os.getenv('MSSQL_COLOMBIA_PASSWORD', 'P3muGP@386x')
        }

def execute_query(query, config):
    """
/* ============================================================================
 * Función         : execute_query
 * Descripción  : Ejecuta una consulta SQL en el servidor de Colombia
 * Fecha            : 2026-03-16
 * Versión          : 1.1.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : SQL Server via pyodbc
 * Ingesta            : query (str), config (dict)
 * Devolución     : pd.DataFrame
 * Uso                  : df = execute_query("SELECT * FROM ...", config)
 * ============================================================================ */
    """
    try:
        conn_str = (
            f"DRIVER={{SQL Server}};"
            f"SERVER={config['server']};"
            f"DATABASE={config['database']};"
            f"UID={config['user']};"
            f"PWD={config['password']};"
            f"Connection Timeout=30;"
        )
        conn = pyodbc.connect(conn_str)
        df = pd.read_sql(query, conn)
        conn.close()
        return df
    except Exception as e:
        st.error(f"Error de conexión o ejecución: {e}")
        return None

def main():
    st.title("🇨🇴 Visor de Datos - Dynamics GP Colombia")
    st.markdown("---")

    config = get_colombia_config()
    
    tablas_disponibles = [
        "MOVGC_VTDOCUMENTOVTACAB",
        "MOVGC_VTDOCUMENTOVTADET",
        "RM00101",
        "RM00201",
        "MAEGC_CFESTADO",
        "MAEGC_CFTIPODOCUMENTO",
        "MAEGC_CFCONCEPTO",
        "MAEGC_PRODUCTOEQUIV"
    ]

    st.sidebar.header("Configuración de Consulta")
    tabla_seleccionada = st.sidebar.selectbox("Seleccione la tabla:", tablas_disponibles)
    limit_rows = st.sidebar.slider("Límite de filas:", 10, 5000, 100)
    
    if st.sidebar.button("📦 Cargar Datos"):
        with st.spinner(f"Consultando {tabla_seleccionada}..."):
            query = f"SELECT TOP {limit_rows} * FROM {tabla_seleccionada} WITH (NOLOCK)"
            df = execute_query(query, config)
            if df is not None:
                st.success(f"Se cargaron {len(df)} filas de la tabla `{tabla_seleccionada}`")
                nulos_count = df.isnull().sum().sum()
                if nulos_count > 0:
                    st.warning(f"⚠️ Se detectaron {nulos_count} valores NULL en la muestra.")
                st.dataframe(df, use_container_width=True)
                csv = df.to_csv(index=False).encode('utf-8')
                st.download_button(
                    label="📥 Descargar muestra como CSV",
                    data=csv,
                    file_name=f"{tabla_seleccionada}_sample.csv",
                    mime="text/csv",
                )
    else:
        st.info("Seleccione una tabla en el panel lateral y presione 'Cargar Datos'.")

    with st.expander("ℹ️ Información de Conexión"):
        st.write(f"**Servidor:** `{config['server']}`")
        st.write(f"**Base de Datos:** `{config['database']}`")
        st.write(f"**Usuario:** `{config['user']}`")

if __name__ == "__main__":
    main()
