# ============================================================================
# Archivo         : config_loader.py
# Descripción     : Carga configuraciones desde archivos JSON
# Autor           : AI Agent
# Fecha           : 2026-02-19
# Versión         : 8.1.0
# Lenguaje        : Python 3.10+
# Uso             : from ajuste.config_loader import cargar_configuraciones
# ============================================================================
"""Cargador de configuraciones JSON para Snowflake Data Factory."""

import json
import os
import logging
from pathlib import Path
from typing import Dict, Any, List

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).parent.parent
CONFIG_DIR = BASE_DIR / "config"


def cargar_json(nombre_archivo: str) -> Dict[str, Any]:
    """
    Carga un archivo JSON desde la carpeta config/.

    Args:
        nombre_archivo: Nombre del archivo JSON (ej: 'paises_config.json')

    Returns:
        Diccionario con las configuraciones
    """
    ruta = CONFIG_DIR / nombre_archivo
    if not ruta.exists():
        raise FileNotFoundError(f"Archivo de configuración no encontrado: {ruta}")

    with open(ruta, 'r', encoding='utf-8') as f:
        return json.load(f)


def cargar_configuraciones() -> Dict[str, Any]:
    """
    Carga todas las configuraciones necesarias para la aplicación.

    Returns:
        Dict con:
            - paises_config: Configuración multi-país
            - reportes_config: Configuración de reportes CNS
            - tablas_tecnicas_lnd: Lista de tablas técnicas
    """
    # Cargar reportes_config y extraer la clave "reportes"
    reportes_json = cargar_json("reportes_config.json")
    reportes_config = reportes_json.get("reportes", {})

    if not reportes_config:
        logger.warning("⚠️ reportes_config está vacío. Verifica config/reportes_config.json")
    else:
        logger.info(f"✅ Cargados {len(reportes_config)} reportes desde reportes_config.json")

    paises_config = cargar_json("paises_config.json")
    logger.info(f"✅ Cargados {len(paises_config)} países desde paises_config.json")

    return {
        "paises_config": paises_config,
        "reportes_config": reportes_config,
        "tablas_tecnicas_lnd": [
            # Tablas Dynamics GP (nombres estándar)
            "RM00101",
            "RM00201",
            "RM20101",
            "RM40401",
            "IV00101",
            "SOP30200",
            "SOP30300",
            "GL00100",
            "GL20000",
            "UVWLOC_GL20000_GL30000",
            # Tablas Genomma (normalizadas a MAYÚSCULAS)
            "MOVGC_VTDOCUMENTOVTACAB",
            "MOVGC_VTDOCUMENTOVTADET",
            "MOVGC_DOCUMENTOXDISTRIBUCION",
            "MAEGC_CFESTADO",
            "MAEGC_CFTIPODOCUMENTO",
            "MAEGC_CFCONCEPTO",
            "MAEGC_PRODUCTO",
            "MAEGC_PRODUCTOEQUIV",
            "MAEGC_LINEA",
            "MAEGC_MARCA",
            "MAEGC_INVALMACEN",
            "MAEGC_INVLOTE",
            # PAUSADO: lista de precios deshabilitada temporalmente
            # "MAEGC_CFLISTAPRECIOCAB",
            # "MAEGC_CFLISTAPRECIODET",
        ],
    }


# Configuración de Snowflake desde variables de entorno con Validación
def obtener_snowflake_config() -> Dict[str, Any]:
    """
    Obtiene y valida la configuración de Snowflake desde variables de entorno.
    Lanza ValueError si faltan variables críticas.
    """
    required_vars = ["SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER", "SNOWFLAKE_PASSWORD"]
    missing = [v for v in required_vars if not os.getenv(v)]

    if missing:
        error_msg = f"Faltan variables de entorno críticas de Snowflake: {', '.join(missing)}"
        logger.error(error_msg)
        raise ValueError(error_msg)

    config = {
        "account":   os.getenv("SNOWFLAKE_ACCOUNT"),
        "user":      os.getenv("SNOWFLAKE_USER"),
        "password":  os.getenv("SNOWFLAKE_PASSWORD"),
        "warehouse": os.getenv("SNOWFLAKE_WAREHOUSE", "GENOMMA"),
        "role":      os.getenv("SNOWFLAKE_ROLE"),
    }

    logger.info(f"✅ Configuración de Snowflake cargada para usuario: {config['user']}")
    return config
