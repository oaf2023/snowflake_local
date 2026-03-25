"""
============================================================================
Archivo         : helpers.py
Descripción     : Funciones auxiliares generales
Autor           : AI Agent / Oscar Fontana
Fecha           : 2026-02-19
Versión         : 1.0.0
Lenguaje        : Python 3.10+
Uso             : from reflex_app.utils.helpers import get_env, calculate_hash
============================================================================
"""

import os
import hashlib
from typing import Any, Optional


def get_env(key: str, default: Any = None) -> Any:
    """
    Obtener variable de entorno con valor por defecto.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    Ingesta     : key (str), default (Any)
    Devolución  : Any - Valor de la variable o default
    """
    value = os.getenv(key)
    return value if value not in (None, "") else default


def calculate_hash(content: str) -> str:
    """
    Calcular hash SHA256 de un texto.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    Ingesta     : content (str) - Contenido a hashear
    Devolución  : str - Hash hexadecimal
    """
    return hashlib.sha256(content.encode()).hexdigest()


def format_number(num: int) -> str:
    """
    Formatear número con separadores de miles.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    Ingesta     : num (int) - Número a formatear
    Devolución  : str - Número formateado (ej: "1,234,567")
    """
    return f"{num:,}"
