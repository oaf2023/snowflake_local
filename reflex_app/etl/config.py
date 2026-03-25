"""
============================================================================
Archivo         : config.py
Descripción     : Configuración centralizada de la aplicación Reflex
Autor           : AI Agent / Oscar Fontana
Fecha           : 2026-02-19
Versión         : 1.0.0
Lenguaje        : Python 3.10+
Uso             : from reflex_app.config import PAISES_CONFIG, SNOWFLAKE_CONFIG
Conexiones      : Lee archivos .env y config/*.json
============================================================================
"""

import os
import json
from pathlib import Path
from typing import Dict, Any
from dotenv import load_dotenv

# Cargar variables de entorno
BASE_DIR = Path(__file__).parent.parent
ENV_FILE = BASE_DIR / ".env"
CONFIG_DIR = BASE_DIR / "config"

load_dotenv(ENV_FILE)

# ============================================================================
# CONFIGURACIÓN DE PAÍSES - DATABASE Y SCHEMA SEPARADOS
# ============================================================================
PAISES_CONFIG = {
    "CHILE": {
        "sql": {
            "server": r"IBMSQLN1\DynamicsChile",
            "db": "GPCPR",
            "user_env": "MSSQL_CHILE_USER",
            "password_env": "MSSQL_CHILE_PASSWORD"
        },
        "snowflake": {
            "database": "DEV_LND",
            "schema_lnd": "_ERP_CHI",
            "schema_stg": "GNM_CHI",
            "database_cns": "DEV_CNS_CHI",
            "schema_cns": "FACTURACION"
        }
    },
    "COLOMBIA": {
        "sql": {
            "server": r"IBMSQLN1\DynamicsColombia",
            "db": "GPCOP",
            "user_env": "MSSQL_COLOMBIA_USER",
            "password_env": "MSSQL_COLOMBIA_PASSWORD"
        },
        "snowflake": {
            "database": "DEV_LND",
            "schema_lnd": "_ERP_COL",
            "schema_stg": "GNM_COL",
            "database_cns": "DEV_CNS_COL",
            "schema_cns": "FACTURACION"
        }
    },
    "ECUADOR": {
        "sql": {
            "server": r"IBMSQLN1\DynamicsEcuador",
            "db": "GPECP",
            "user_env": "MSSQL_ECUADOR_USER",
            "password_env": "MSSQL_ECUADOR_PASSWORD"
        },
        "snowflake": {
            "database": "DEV_LND",
            "schema_lnd": "_ERP_ECU",
            "schema_stg": "GNM_ECU",
            "database_cns": "DEV_CNS_ECU",
            "schema_cns": "FACTURACION"
        }
    }
}

# ============================================================================
# CONFIGURACIÓN DE SNOWFLAKE
# ============================================================================
SNOWFLAKE_CONFIG = {
    "account": os.getenv("SNOWFLAKE_ACCOUNT"),
    "user": os.getenv("SNOWFLAKE_USER"),
    "password": os.getenv("SNOWFLAKE_PASSWORD"),
    "warehouse": os.getenv("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH"),
    "role": os.getenv("SNOWFLAKE_ROLE", "SYSADMIN"),
}

# ============================================================================
# TABLAS DISPONIBLES PARA DESCARGA
# ============================================================================
TABLAS_DISPONIBLES = [
    "RM00101",  # Customer Master
    "RM00201",  # Customer Address
    "SOP30200",  # Sales History Header
    "SOP30300",  # Sales History Detail
]

# ============================================================================
# VERIFICACIÓN DE CREDENCIALES
# ============================================================================
def verificar_credenciales_snowflake() -> bool:
    """Verificar que las credenciales de Snowflake estén configuradas."""
    return all([
        SNOWFLAKE_CONFIG["account"],
        SNOWFLAKE_CONFIG["user"],
        SNOWFLAKE_CONFIG["password"]
    ])


def cargar_configuracion_paises() -> Dict[str, Any]:
    """
    Cargar configuración de países desde JSON si existe, sino usar PAISES_CONFIG.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    Devolución  : Dict - Configuración de países
    """
    config_path = CONFIG_DIR / "paises_config.json"
    if config_path.exists():
        with open(config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return PAISES_CONFIG


def cargar_configuracion_reportes() -> Dict[str, Any]:
    """
    Cargar configuración de reportes desde JSON.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    Devolución  : Dict - Configuración de reportes
    """
    config_path = CONFIG_DIR / "reportes_config.json"
    if config_path.exists():
        with open(config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}
