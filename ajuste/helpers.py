# ============================================================================
# Archivo         : helpers.py
# Descripción     : Funciones auxiliares para Snowflake Data Factory
# Autor           : AI Agent / Oscar Fontana
# Fecha           : 2026-02-19
# Versión         : 8.1.0
# Lenguaje        : Python 3.10+
# Uso             : from ajuste.helpers import *
# ============================================================================
"""Funciones auxiliares: normalización, validación, credenciales, etc."""

import os
import re
import unicodedata
import hashlib
import subprocess
from pathlib import Path
from typing import Any, Optional, Tuple, List, Dict

BASE_DIR = Path(__file__).parent.parent


def normalize_text(text: str) -> str:
    """
    Normaliza texto a formato válido Snowflake (FASE 2).
    Reglas: año→ANIO, ñ→N, eliminar acentos, MAYÚSCULAS.
    """
    if not isinstance(text, str):
        text = str(text)
    if not text or not text.strip():
        return text
    # Excepción crítica: "año" → "ANIO" (antes de eliminar acentos)
    if "año" in text.lower():
        text = re.sub(r"año", "ANIO", text, flags=re.IGNORECASE)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("ñ", "N").replace("Ñ", "N")
    return text.upper()


def validate_column_name(name: str, max_length: int = 128) -> str:
    """Valida y normaliza nombre de columna según Manual § 9.1."""
    if not isinstance(name, str):
        name = str(name) if name is not None else "COLUMN"
    if not name or not name.strip():
        return "COLUMN"
    name = normalize_text(name)
    name = re.sub(r"[^A-Z0-9_]", "_", name)
    name = re.sub(r"_+", "_", name).strip("_")
    if name and name[0].isdigit():
        name = f"COL_{name}"
    return (name[:max_length] if len(name) > max_length else name) or "COLUMN"


def validate_table_name(name: str, max_length: int = 50) -> str:
    """Valida y normaliza nombre de tabla según Manual § 5.2 (SIN sufijos)."""
    if not isinstance(name, str):
        name = str(name) if name is not None else "TABLE"
    if not name or not name.strip():
        return "TABLE"
    name = normalize_text(name)
    name = re.sub(r"[^A-Z0-9_]", "_", name)
    name = re.sub(r"_+", "_", name).strip("_")
    if name and name[0].isdigit():
        name = f"TABLE_{name}"
    return (name[:max_length] if len(name) > max_length else name) or "TABLE"


def validate_schema_name(name: str, max_length: int = 30) -> str:
    """
    Valida y normaliza nombre de schema según Manual § 4.2.
    IMPORTANTE: preserva underscore inicial (_ERP_CHI es válido).
    """
    if not isinstance(name, str):
        name = str(name) if name is not None else "SCHEMA"
    if not name or not name.strip():
        return "SCHEMA"
    starts_with_underscore = name.startswith("_")
    name = normalize_text(name)
    name = re.sub(r"[^A-Z0-9_]", "_", name)
    name = re.sub(r"_+", "_", name).rstrip("_")
    if starts_with_underscore and not name.startswith("_"):
        name = "_" + name
    return (name[:max_length] if len(name) > max_length else name) or "SCHEMA"


def get_env(key: str, default: Any = None) -> Any:
    """Obtener variable de entorno con fallback seguro."""
    value = os.getenv(key)
    return value if value not in (None, "") else default


def calculate_hash(content: str) -> str:
    """Calcular SHA-256 de un string."""
    return hashlib.sha256(content.encode()).hexdigest()


def get_git_sha() -> str:
    """Obtener SHA del último commit git."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True, text=True, cwd=BASE_DIR
        )
        return result.stdout.strip()[:7] if result.returncode == 0 else "unknown"
    except Exception:
        return "unknown"


def get_snowflake_db_schema(
    paises_config: Dict, snowflake_config: Dict, pais: str, capa: str = "lnd"
) -> Tuple[str, str]:
    """
    Devuelve (database, schema) para un país y capa específica.
    LND → DEV_LND | STG → DEV_STG | CNS → DEV_CNS_{PAIS}.
    """
    cfg = paises_config.get(pais, {}).get("snowflake", {})
    capa = capa.lower()

    if capa == "lnd":
        database   = cfg.get("database", "DEV_LND")
        schema_key = "schema_lnd"
    elif capa == "stg":
        database   = cfg.get("database_stg", "DEV_STG")
        schema_key = "schema_stg"
    elif capa == "cns":
        database   = cfg.get("database_cns", f"DEV_CNS_{pais}")
        schema_key = "schema_cns"
    else:
        database   = cfg.get("database", "DEV_LND")
        schema_key = f"schema_{capa}"

    schema = cfg.get(schema_key) or snowflake_config.get(f"schema_{pais.lower()}", "_ERP_CHI")

    if not database or not str(database).strip():
        raise ValueError(f"Database vacío para {pais} (capa: {capa})")
    if not schema or not str(schema).strip():
        raise ValueError(f"Schema vacío para {pais} (capa: {capa})")

    schema_normalized = validate_schema_name(str(schema), max_length=30)
    if not schema_normalized.strip():
        raise ValueError(f"Schema resultó vacío tras normalizar para {pais} ({capa})")

    return str(database).strip(), schema_normalized


def resolve_mssql_credentials(
    paises_config: Dict, pais: str
) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    """Resolver credenciales SQL Server desde .env para un país."""
    cfg = paises_config.get(pais, {}).get("sql", {})
    server   = cfg.get("server")
    database = cfg.get("db")
    user     = get_env(cfg.get("user_env",     f"MSSQL_{pais}_USER"))
    password = get_env(cfg.get("password_env", f"MSSQL_{pais}_PASSWORD"))
    if not server:
        return None, None, None, f"Falta SERVER para {pais}"
    if not user:
        return None, None, None, f"Falta USER para {pais} en .env"
    if not password:
        return None, None, None, f"Falta PASSWORD para {pais} en .env"
    return server, user, password, database


def resolve_snowflake_credentials(
    paises_config: Dict, snowflake_config: Dict, pais: str = "CHILE"
) -> Tuple[Optional[Dict], Optional[str]]:
    """Resolver credenciales Snowflake desde .env."""
    required = ["account", "user", "password"]
    missing  = [k for k in required if not snowflake_config.get(k)]
    if missing:
        return None, f"Faltan credenciales Snowflake: {', '.join(missing)}"
    try:
        database, schema = get_snowflake_db_schema(paises_config, snowflake_config, pais, capa="lnd")
    except ValueError as exc:
        return None, str(exc)
    return {
        "account":   snowflake_config["account"],
        "user":      snowflake_config["user"],
        "password":  snowflake_config["password"],
        "warehouse": snowflake_config["warehouse"],
        "database":  database,
        "schema":    schema,
        "role":      snowflake_config["role"],
    }, None


def adapt_query_params(
    query: str, params: Optional[List[Any]], driver: str
) -> Tuple[str, Optional[tuple]]:
    """Adaptar parámetros de query según driver (pymssql usa %s, pyodbc usa ?)."""
    if not params:
        return query, None
    if driver == "pyodbc":
        query = query.replace("%s", "?")
        return query, tuple(str(p) for p in params)
    return query, tuple(params)
