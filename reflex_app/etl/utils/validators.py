"""
============================================================================
Archivo         : validators.py
Descripción     : Funciones de validación y normalización de nombres
                  según Manual Nomenclatura Snowflake
Autor           : AI Agent / Oscar Fontana
Fecha           : 2026-02-19
Versión         : 1.0.0
Lenguaje        : Python 3.10+
Uso             : from reflex_app.utils.validators import normalize_text
Conexiones      : Utilizado por connection_agent.py y etl_agent.py
============================================================================
"""

import re
import unicodedata
from typing import Tuple

def normalize_text(text: str) -> str:
    """
    Normalizar texto según Manual Nomenclatura Snowflake Sección 9.1.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    Ingesta     : text (str) - Texto a normalizar
    Devolución  : str - Texto normalizado en UPPERCASE sin acentos
    """
    if not isinstance(text, str):
        text = str(text)
    if not text or text.strip() == "":
        return text
    
    text_lower = text.lower()
    if 'año' in text_lower:
        text = re.sub(r'año', 'ANIO', text, flags=re.IGNORECASE)
    
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(c for c in text if not unicodedata.combining(c))
    text = text.replace('ñ', 'N').replace('Ñ', 'N')
    text = text.upper()
    return text


def validate_column_name(name: str, max_length: int = 128) -> str:
    """
    Validar nombre de columna según Manual Nomenclatura 9.1.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    Ingesta     : name (str), max_length (int) - Nombre y longitud máxima
    Devolución  : str - Nombre validado (UPPERCASE, sin caracteres especiales)
    """
    if not isinstance(name, str):
        name = str(name) if name is not None else "COLUMN"
    if not name or name.strip() == "":
        return "COLUMN"
    
    name = normalize_text(name)
    name = re.sub(r'[^A-Z0-9_]', '_', name)
    name = re.sub(r'_+', '_', name)
    name = name.strip('_')
    
    if name and name[0].isdigit():
        name = f"COL_{name}"
    
    if len(name) > max_length:
        name = name[:max_length]
    
    return name if name else "COLUMN"


def validate_table_name(name: str, max_length: int = 50) -> str:
    """
    Validar nombre de tabla según Manual Nomenclatura 5.2.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    Ingesta     : name (str), max_length (int) - Nombre y longitud máxima
    Devolución  : str - Nombre validado (UPPERCASE, sin caracteres especiales)
    """
    if not isinstance(name, str):
        name = str(name) if name is not None else "TABLE"
    if not name or name.strip() == "":
        return "TABLE"
    
    name = normalize_text(name)
    name = re.sub(r'[^A-Z0-9_]', '_', name)
    name = re.sub(r'_+', '_', name)
    name = name.strip('_')
    
    if name and name[0].isdigit():
        name = f"TABLE_{name}"
    
    if len(name) > max_length:
        name = name[:max_length]
    
    return name if name else "TABLE"


def validate_schema_name(name: str, max_length: int = 30) -> str:
    """
    Validar nombre de schema según Manual Nomenclatura 4.2.
    NO elimina underscore inicial.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    Ingesta     : name (str), max_length (int) - Nombre y longitud máxima
    Devolución  : str - Nombre validado (UPPERCASE, preserva _ inicial)
    """
    if not isinstance(name, str):
        name = str(name) if name is not None else "SCHEMA"
    if not name or name.strip() == "":
        return "SCHEMA"
    
    name = normalize_text(name)
    starts_with_underscore = name.startswith('_')
    
    name = re.sub(r'[^A-Z0-9_]', '_', name)
    name = re.sub(r'_+', '_', name)
    name = name.rstrip('_')
    
    if starts_with_underscore and not name.startswith('_'):
        name = '_' + name
    
    if len(name) > max_length:
        name = name[:max_length]
    
    return name if name else "SCHEMA"


def get_snowflake_db_schema(paises_config: dict, pais: str, capa: str = "lnd") -> Tuple[str, str]:
    """
    Obtener database y schema para un país y capa específicos.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    Ingesta     : paises_config (dict), pais (str), capa (str)
    Devolución  : Tuple[str, str] - (database, schema)
    """
    cfg = paises_config.get(pais, {}).get('snowflake', {})
    database = cfg.get('database', 'DEV_LND')
    schema_key = f"schema_{capa.lower()}"
    schema = cfg.get(schema_key)
    
    if not database:
        raise ValueError(f"No hay database configurada para {pais}")
    if not schema:
        raise ValueError(f"No hay schema configurada para {pais} (capa: {capa})")
    
    schema = validate_schema_name(schema, max_length=30)
    return database, schema


def get_snowflake_cns_config(paises_config: dict, pais: str) -> Tuple[str, str]:
    """
    Obtener database y schema para capa CNS de un país.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    Ingesta     : paises_config (dict), pais (str)
    Devolución  : Tuple[str, str] - (database_cns, schema_cns)
    """
    cfg = paises_config.get(pais, {}).get('snowflake', {})
    database_cns = cfg.get('database_cns', 'DEV_CNS_CHI')
    schema_cns = cfg.get('schema_cns', 'FACTURACION')
    
    if not database_cns:
        raise ValueError(f"No hay database_cns configurada para {pais}")
    if not schema_cns:
        raise ValueError(f"No hay schema_cns configurada para {pais}")
    
    schema_cns = validate_schema_name(schema_cns, max_length=30)
    return database_cns, schema_cns
