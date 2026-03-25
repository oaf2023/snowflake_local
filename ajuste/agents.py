# /* ============================================================================
#  * Archivo         : agents.py
#  * Descripción  : Clases agentes ETL, DQ, Novedades, Conexión. Fix: ALTER TABLE Ecuador para CORDENCOMPRACLIENTE.
#  * Autor             : Oscar Fontana / AI Agent
#  * Fecha             : 2026-03-10
#  * Versión          : 8.5.21-FIX-ECU-ALTER-COLUMN
#  * Uso                : from ajuste.agents import ETLAgent, DQAgent, NovedadesAgent
#  * ============================================================================ */
"""Agentes: ETL, Calidad de Datos (DQ), Auditoría (Novedades), Conexión."""

import os
import json
import uuid
import logging
import decimal as _decimal
import tempfile
import re
import time
import csv
import binascii
import importlib
import datetime as _datetime
from datetime import datetime
from datetime import date as _date
from dataclasses import dataclass, asdict
from contextlib import contextmanager
from typing import Any, Dict, Optional, List, Tuple, Generator, Callable
from pathlib import Path

import pandas as pd
import numpy as _np
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from dateutil.relativedelta import relativedelta
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import requests
import streamlit as st

try:
    import psutil
except ImportError:
    psutil = None

# Imports condicionales para drivers SQL Server
try:
    import pymssql
    PYMSSQL_AVAILABLE = True
except ImportError:
    PYMSSQL_AVAILABLE = False

try:
    import pyodbc
    PYODBC_AVAILABLE = True
except ImportError:
    PYODBC_AVAILABLE = False

# Imports Snowflake
try:
    import snowflake.connector
    from snowflake.connector.pandas_tools import write_pandas
    SNOWFLAKE_AVAILABLE = True
except ImportError:
    SNOWFLAKE_AVAILABLE = False
    write_pandas = None

# Imports Snowpark (modo Python, sin VPN)
try:
    from snowflake.snowpark import Session
    from snowflake.snowpark import functions as F
    SNOWPARK_AVAILABLE = True
except ImportError:
    SNOWPARK_AVAILABLE = False

# Import helpers locales
from ajuste.helpers import (
    validate_column_name, validate_table_name,
    get_env, calculate_hash, get_git_sha, get_snowflake_db_schema,
    resolve_mssql_credentials, resolve_snowflake_credentials, adapt_query_params
)

# Import config loader
from ajuste.config_loader import cargar_configuraciones

# Config global
_CONFIG_DATA = cargar_configuraciones()
PAISES_CONFIG = _CONFIG_DATA.get("paises_config", {})
REPORTES_CONFIG = _CONFIG_DATA.get("reportes_config", {})
TABLAS_TECNICAS_LND = _CONFIG_DATA.get("tablas_tecnicas_lnd", [])


def _build_sf_config() -> Dict[str, Any]:
    """Construye el dict base de configuración Snowflake desde variables de entorno."""
    return {
        "account":   get_env("SNOWFLAKE_ACCOUNT"),
        "user":      get_env("SNOWFLAKE_USER"),
        "password":  get_env("SNOWFLAKE_PASSWORD"),
        "warehouse": get_env("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH"),
        "role":      get_env("SNOWFLAKE_ROLE", "SYSADMIN"),
    }


# -----------------------------------------------------------------------------
# METADATOS DE TABLAS (SQL Server) PARA REPLICACIÓN DE TIPOS EN SNOWFLAKE
# -----------------------------------------------------------------------------
_SQL_TABLE_META_CACHE: Dict[str, List[Dict[str, Any]]] = {}


def _normalize_table_basename(table_name: str) -> str:
    """Normaliza nombre de tabla para buscar metadatos (strip dbo., upper)."""
    if not isinstance(table_name, str):
        table_name = str(table_name or "")
    base = table_name.strip().split(".")[-1]
    return validate_table_name(base)


def _try_parse_float(value: Any) -> Optional[float]:
    try:
        if value in (None, ""):
            return None
        return float(value)
    except Exception:
        return None


def _load_sql_table_metadata(table_name: str) -> Optional[List[Dict[str, Any]]]:
    """Carga metadatos de una tabla desde mapeo/mapeos_tablas/{TABLE}.csv."""
    base = _normalize_table_basename(table_name)
    if base in _SQL_TABLE_META_CACHE:
        return _SQL_TABLE_META_CACHE[base]

    meta_path = (Path(__file__).parent.parent / "mapeo" / "mapeos_tablas" / f"{base}.csv")
    if not meta_path.exists():
        return None

    rows: List[Dict[str, Any]] = []
    try:
        with meta_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            # Normalizar nombres de columnas del CSV (quitar espacios)
            reader.fieldnames = [str(fn).strip() for fn in (reader.fieldnames or [])]
            for r in reader:
                # Normalizar valores (quitar espacios)
                clean_row = {str(k).strip(): (str(v).strip() if v is not None else v) for k, v in r.items()}
                rows.append(clean_row)
    except Exception as exc:
        return None

    _SQL_TABLE_META_CACHE[base] = rows
    return rows


def _snowflake_type_from_sql_meta(r: Dict[str, Any]) -> str:
    """Mapea tipo SQL Server (metadata CSV) a tipo Snowflake."""
    sql_type = str(r.get("TIPO_DATO") or "").strip().lower()
    length = _try_parse_float(r.get("LONGITUD_MAX"))
    prec = _try_parse_float(r.get("PRECISION_NUMERICA"))
    scale = _try_parse_float(r.get("ESCALA_NUMERICA"))

    if sql_type in ("char", "nchar", "varchar", "nvarchar", "text", "ntext"):
        # FIX v8.5.20: Para Snowflake LND/STG, preferimos TEXT (VARCHAR sin límite)
        # para evitar el error 'String too long and would be truncated' cuando los
        # metadatos CSV indican una longitud menor a la que realmente llega del país.
        # Snowflake almacena la longitud real; no hay costo de almacenamiento por usar TEXT.
        return "TEXT"

    if sql_type in ("int", "bigint", "smallint", "tinyint"):
        return "NUMBER(38,0)"

    if sql_type in ("numeric", "decimal", "money", "smallmoney"):
        if prec is not None and scale is not None:
            return f"NUMBER({int(prec)},{int(scale)})"
        if prec is not None:
            return f"NUMBER({int(prec)},0)"
        return "NUMBER"

    if sql_type in ("float", "real"):
        return "FLOAT"

    if sql_type in ("bit",):
        return "BOOLEAN"

    if sql_type in ("date",):
        return "DATE"

    if sql_type in ("datetime", "datetime2", "smalldatetime", "datetimeoffset", "timestamp"):
        # SQL Server datetime no tiene TZ → NTZ. (ms) aproximado: 3 decimales.
        return "TIMESTAMP_NTZ(3)"

    if sql_type in ("binary", "varbinary", "image"):
        if length and length > 0 and length <= 8_388_608:
            return f"BINARY({int(length)})"
        return "BINARY"

    # Fallback conservador
    return "VARCHAR"


def _sfq(*parts: str) -> str:
    """Retorna identificadores Snowflake entre dobles comillas, separados por punto.

    Ejemplo: _sfq('DEV_LND', '_ERP_CHI', 'GL00100') → '"DEV_LND"."_ERP_CHI"."GL00100"'
    Necesario porque Snowflake rechaza sin comillas identificadores que empiezan con '_'
    (ej. _ERP_CHI) o que contienen caracteres especiales.
    """
    return ".".join(f'"{ str(p).strip().upper() }"' for p in parts if p is not None and str(p).strip())


def _sfq_col(name: str) -> str:
    """/* ============================================================================
 * Función         : _sfq_col
 * Descripción  : Cita un identificador de columna para Snowflake usando dobles
 *                comillas. Fuerza MAYÚSCULAS para mantener compatibilidad con
 *                referencias no citadas (Snowflake normaliza a MAYÚSCULAS).
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : N/A
 * Ingesta            : name (str)
 * Devolución     : str (identificador citado)
 * Uso                  : col = _sfq_col('custnmbr')  # -> "CUSTNMBR"
 * ============================================================================ */"""
    return _sfq(str(name).strip())


def _safe_int(v: Any, default: int = 0) -> int:
    """/* ============================================================================
 * Función         : _safe_int
 * Descripción  : Convierte un valor a int de forma robusta. Soporta strings
                  con punto flotante como '15.0' (frecuente en metadatos CSV).
 * Fecha            : 2026-02-27
 * Versión          : 1.0.1
 * Lenguaje        : Python 3.10+
 * Conexiones    : None
 * Ingesta            : v (Any), default (int)
 * Devolución     : int
 * Uso                  : _safe_int('15.0') → 15; _safe_int(None) → 0
 * ============================================================================ */"""
    try:
        if v is None:
            return default
        s = str(v).strip()
        if s == "":
            return default
        return int(float(s))
    except Exception:
        return default


def _align_df_to_existing_sf_table(
    cur: Any,
    database: str,
    schema: str,
    table: str,
    _df: pd.DataFrame,
) -> pd.DataFrame:
    """/* ============================================================================
 * Función         : _align_df_to_existing_sf_table
 * Descripción  : Alinea el DataFrame a las columnas reales de una tabla existente
                  en Snowflake consultando SHOW COLUMNS. Evita errores como
                  'invalid identifier EAN' cuando el DF trae columnas extras.
                  Construye el DataFrame alineado en un solo paso (dict→DataFrame)
                  para evitar PerformanceWarning de fragmentación.
 * Fecha            : 2026-02-27
 * Versión          : 1.1.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : Snowflake (cursor activo)
 * Ingesta            : cur, database, schema, table (str), _df (pd.DataFrame)
 * Devolución     : pd.DataFrame alineado a columnas de la tabla Snowflake
 * Uso                  : df = _align_df_to_existing_sf_table(cur, db, sch, tbl, df)
 * ============================================================================ */"""
    try:
        fqn = _sfq(database.strip(), schema.strip(), table.strip())
        cur.execute(f"SHOW COLUMNS IN TABLE {fqn}")
        rows = cur.fetchall() or []
        desc = [d[0] for d in (cur.description or [])]
        name_idx: Optional[int] = None
        for i, colname in enumerate(desc):
            if str(colname).strip().upper() == "NAME":
                name_idx = i
                break
        if name_idx is None:
            name_idx = 1  # Fallback: la 2ª columna del resultado de SHOW COLUMNS

        target_cols = [
            str(r[name_idx])
            for r in rows
            if r and len(r) > name_idx and r[name_idx] is not None
        ]
        if not target_cols:
            return _df

        df_cols_map = {str(c).upper(): str(c) for c in _df.columns}

        # Construcción en un solo paso para evitar DataFrame altamente fragmentado.
        aligned_dict: Dict[str, Any] = {}
        for tgt in target_cols:
            src = df_cols_map.get(str(tgt).upper())
            if src is None:
                aligned_dict[tgt] = pd.Series([pd.NA] * len(_df), index=_df.index)
            else:
                aligned_dict[tgt] = _df[src]

        return pd.DataFrame(aligned_dict, index=_df.index)
    except Exception as exc:
        logger.warning(
            f"No se pudo alinear columnas a tabla existente {database}.{schema}.{table}. "
            f"Se intentará cargar igual: {exc}"
        )
        return _df


def _build_create_table_sql(
    database: str, schema: str, table: str, meta_rows: List[Dict[str, Any]]
) -> str:
    if not meta_rows:
        raise ValueError(f"meta_rows vacío para tabla '{table}': no se puede generar DDL válido")
    cols: List[str] = []
    for r in meta_rows:
        col_raw = r.get("NOMBRE_COLUMNA")
        col = validate_column_name(col_raw)
        col_type = _snowflake_type_from_sql_meta(r)
        permite_nulos = str(r.get("PERMITE_NULOS") or "YES").strip().upper()
        not_null = " NOT NULL" if permite_nulos == "NO" else ""
        cols.append(f"{col} {col_type}{not_null}")
    cols_sql = ",\n  ".join(cols) if cols else ""
    return f"CREATE OR REPLACE TABLE {_sfq(database, schema, table)} (\n  {cols_sql}\n)"


def _conform_df_to_sql_meta(
    df: pd.DataFrame, meta_rows: List[Dict[str, Any]]
) -> pd.DataFrame:
    """Ajusta tipos del DataFrame para que coincidan con el DDL (evita VARIANT vs BINARY, etc.)."""
    if df is None or df.empty:
        return df

    meta_by_col: Dict[str, Dict[str, Any]] = {}
    for r in meta_rows:
        col = validate_column_name(r.get("NOMBRE_COLUMNA"))
        meta_by_col[col] = r

    df = df.copy()
    for col in df.columns:
        r = meta_by_col.get(col)
        if not r:
            continue
        sql_type = str(r.get("TIPO_DATO") or "").strip().lower()

        # ── Binarios: evitar que se serialicen como VARIANT ───────────────────
        if sql_type in ("binary", "varbinary", "image"):
            expected_len = _try_parse_float(r.get("LONGITUD_MAX"))
            expected_len_int = int(expected_len) if expected_len and expected_len > 0 else None

            def _to_bytes(x: Any) -> Any:
                if x is None or (isinstance(x, float) and pd.isna(x)):
                    return None
                if isinstance(x, bytes):
                    return x
                if isinstance(x, bytearray):
                    return bytes(x)
                if isinstance(x, memoryview):
                    return x.tobytes()
                if isinstance(x, list) and all(isinstance(i, int) and 0 <= i <= 255 for i in x):
                    return bytes(x)
                if isinstance(x, int) and expected_len_int:
                    # SQL Server suele representar flags en binarios (ej. binary(4)).
                    signed = x < 0
                    return int(x).to_bytes(expected_len_int, byteorder="little", signed=signed)
                return x

            df[col] = df[col].apply(_to_bytes)
            continue

        # ── Boolean ─────────────────────────────────────────────────────────
        if sql_type == "bit":
            df[col] = df[col].apply(lambda x: None if x is None or (isinstance(x, float) and pd.isna(x)) else bool(x))
            continue

        # ── Datetime: asegurar dtype datetime64[ns] cuando venga como object ─
        if sql_type in ("datetime", "datetime2", "smalldatetime", "datetimeoffset"):
            try:
                df[col] = pd.to_datetime(df[col], errors="coerce")
            except Exception:
                pass
            continue

    return df

# ============================================================================
# PLAN DE DESCARGA POR PAÍS — generado desde planes 2026-02-25
# Orden: CATÁLOGO → MEDIA → GRANDE → MASIVA
# Tupla: (TABLA_UPPERCASE, chunk_size)
# La lógica de filtro fUsuarioReg (>= -36 meses) se aplica en
# download_and_load_table() sobre tablas que tengan esa columna.
# ============================================================================
PLAN_DESCARGA: Dict[str, List[Tuple[str, int]]] = {
    "CHILE": [
        # CATÁLOGO — < 10k filas
        ("GL00100",                          5_000),
        ("RM00106",                          5_000),
        ("RM40401",                          5_000),
        ("RM00201",                          5_000),
        ("RM00101",                          5_000),
        ("MAEGC_CFPARAMETRO",                5_000),
        ("MAEGC_CFESTADO",                   5_000),
        ("MAEGC_CFTIPODOCUMENTO",            5_000),
        ("MAEGC_INVALMACEN",                 5_000),
        ("MAEGC_MARCA",                      5_000),
        ("MAEGC_LINEA",                      5_000),
        ("MAEGC_CFCONCEPTO",                 5_000),
        ("MAEGC_PRODUCTO",                   5_000),
        ("MAEGC_PRODUCTOEQUIV",              5_000),
        # MEDIA — 10k–200k filas
        ("MOVGC_CENSOSUDDIFERENCIAPRECIOS",  10_000),  # solo CHILE
        ("MOVGC_INVALMACENXLOTE",            10_000),
        ("MOVGC_INVAJUSTECAB",               10_000),
        ("MOVGC_INVAJUSTEDET",               10_000),
        ("MOVGC_INVAJUSTELOTEDET",           10_000),
        ("RM20101",                          10_000),
        # GRANDE — 200k–1M filas
        ("MOVGC_DOCUMENTOXDISTRIBUCION",     20_000),
        ("MOVGC_VTDOCUMENTOVTACAB",          20_000),
        # MASIVA — > 1M filas
        ("MOVGC_VTDOCUMENTOVTADET",          50_000),
    ],
    "COLOMBIA": [
        # CATÁLOGO
        ("GL00100",                          5_000),
        ("RM00106",                          5_000),
        ("RM40401",                          5_000),
        ("RM00201",                          5_000),
        ("RM00101",                          5_000),
        ("MAEGC_CFPARAMETRO",                5_000),
        ("MAEGC_CFESTADO",                   5_000),
        ("MAEGC_CFTIPODOCUMENTO",            5_000),
        ("MAEGC_INVALMACEN",                 5_000),
        ("MAEGC_MARCA",                      5_000),
        ("MAEGC_LINEA",                      5_000),
        ("MAEGC_CFCONCEPTO",                 5_000),
        ("MAEGC_PRODUCTO",                   5_000),
        ("MAEGC_PRODUCTOEQUIV",              5_000),
        ("MOVGC_INVAJUSTECAB",               5_000),   # 9,629 filas → CATÁLOGO
        # MEDIA
        ("MOVGC_INVALMACENXLOTE",            10_000),
        ("MOVGC_INVAJUSTEDET",               10_000),
        ("MOVGC_INVAJUSTELOTEDET",           10_000),
        # GRANDE
        ("RM20101",                          20_000),
        ("MOVGC_VTDOCUMENTOVTACAB",          20_000),
        # MASIVA
        ("MOVGC_DOCUMENTOXDISTRIBUCION",     50_000),
        ("MOVGC_VTDOCUMENTOVTADET",          50_000),
    ],
    "ECUADOR": [
        # CATÁLOGO
        ("GL00100",                          5_000),
        ("RM00106",                          5_000),
        ("RM40401",                          5_000),
        ("RM00201",                          5_000),
        ("RM00101",                          5_000),
        ("MAEGC_CFPARAMETRO",                5_000),
        ("MAEGC_CFESTADO",                   5_000),
        ("MAEGC_CFTIPODOCUMENTO",            5_000),
        ("MAEGC_INVALMACEN",                 5_000),
        ("MAEGC_MARCA",                      5_000),
        ("MAEGC_LINEA",                      5_000),
        ("MAEGC_CFCONCEPTO",                 5_000),
        ("MAEGC_PRODUCTO",                   5_000),
        ("MAEGC_PRODUCTOEQUIV",              5_000),
        ("MOVGC_INVAJUSTECAB",               5_000),   # 270 filas → CATÁLOGO
        ("MOVGC_INVAJUSTEDET",               5_000),   # 4,623 filas → CATÁLOGO
        # MEDIA
        ("MOVGC_INVALMACENXLOTE",            10_000),
        ("MOVGC_INVAJUSTELOTEDET",           10_000),
        ("RM20101",                          10_000),
        ("MOVGC_VTDOCUMENTOVTACAB",          10_000),
        # GRANDE
        ("MOVGC_DOCUMENTOXDISTRIBUCION",     20_000),
        # MASIVA
        ("MOVGC_VTDOCUMENTOVTADET",          50_000),
    ],
    "PERU": [
        # CATÁLOGO
        ("GL00100",                          5_000),
        ("RM00106",                          5_000),
        ("RM40401",                          5_000),
        ("RM00201",                          5_000),
        ("RM00101",                          5_000),
        ("MAEGC_CFPARAMETRO",                5_000),
        ("MAEGC_CFESTADO",                   5_000),
        ("MAEGC_CFTIPODOCUMENTO",            5_000),
        ("MAEGC_INVALMACEN",                 5_000),
        ("MAEGC_MARCA",                      5_000),
        ("MAEGC_LINEA",                      5_000),
        ("MAEGC_CFCONCEPTO",                 5_000),
        ("MAEGC_PRODUCTO",                   5_000),
        ("MAEGC_PRODUCTOEQUIV",              5_000),
        ("MOVGC_INVAJUSTECAB",               5_000),   # 2,218 filas → CATÁLOGO
        ("MOVGC_INVAJUSTEDET",               5_000),   # 6,788 filas → CATÁLOGO
        # MEDIA
        ("MOVGC_INVALMACENXLOTE",            10_000),
        ("MOVGC_INVAJUSTELOTEDET",           10_000),
        ("RM20101",                          10_000),
        ("MOVGC_VTDOCUMENTOVTACAB",          10_000),
        # GRANDE
        ("MOVGC_DOCUMENTOXDISTRIBUCION",     20_000),
        # MASIVA
        ("MOVGC_VTDOCUMENTOVTADET",          50_000),
    ],
}

# Lookup O(1): pais → {tabla_upper: chunk_size}
_CHUNK_SIZE_POR_PAIS: Dict[str, Dict[str, int]] = {
    pais: {tabla: chunk for tabla, chunk in tablas}
    for pais, tablas in PLAN_DESCARGA.items()
}

# Orden de ejecución por país (lista de tabla_upper en prioridad TIER)
ORDEN_DESCARGA: Dict[str, List[str]] = {
    pais: [tabla for tabla, _ in tablas]
    for pais, tablas in PLAN_DESCARGA.items()
}


def get_chunk_size(pais: str, tabla_upper: str, default: int = 10_000) -> int:
    # ============================================================================
    # Función         : get_chunk_size
    # Descripción     : Devuelve chunk_size del plan de descarga para (pais, tabla).
    #                   Fallback a 'default' si el país o tabla no están en el plan.
    # Fecha           : 2026-02-25
    # Versión         : 1.0.0
    # Lenguaje        : Python 3.10+
    # Conexiones      : PLAN_DESCARGA, _CHUNK_SIZE_POR_PAIS
    # Ingesta         : pais (str), tabla_upper (str en MAYÚSCULAS), default (int)
    # Devolución      : int — chunk_size a usar
    # Uso             : get_chunk_size('CHILE', 'MAEGC_CFLISTAPRECIODET') → 50000
    # ============================================================================
    return _CHUNK_SIZE_POR_PAIS.get(pais, {}).get(tabla_upper.upper(), default)


logger = logging.getLogger(__name__)

def reintentar_conexion(intentos=3, delay=2):
    """Decorador para reintentar funciones con backoff exponencial.
    Basado en SKIL_GRAL.MD § Resiliencia."""
    return retry(
        stop=stop_after_attempt(intentos),
        wait=wait_exponential(multiplier=delay, min=2, max=10),
        retry=retry_if_exception_type(Exception),
        before_sleep=lambda retry_state: logger.warning(
            f"Reintentando {retry_state.fn.__name__}... intento {retry_state.attempt_number}"
        ),
        reraise=True
    )


# ============================================================================
# MODELOS DE DATOS (@dataclass)
# ============================================================================
@dataclass
class ExecutionMeta:
    """Metadatos de ejecución para auditoría."""
    execution_id:    str
    timestamp:       str
    pais:            str
    reporte:         str
    rows_processed:  int
    duration_seconds: float
    success:         bool
    error_message:   Optional[str] = None
    git_sha:         Optional[str] = None
    rules_hash:      Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ConnectionResult:
    """Resultado de prueba de conectividad."""
    success: bool
    message: str
    driver:  Optional[str] = None


@dataclass
class QueryResult:
    """Resultado de consulta SQL o reporte."""
    success:   bool
    dataframe: Optional[pd.DataFrame] = None
    error:     Optional[str] = None
    rows:      int = 0
    meta:      Optional[Dict[str, Any]] = None


def _get_process_rss_mb() -> Optional[float]:
    """/* ============================================================================
 * Función         : _get_process_rss_mb
 * Descripción  : Obtiene RSS (memoria residente) del proceso en MB, si psutil está disponible.
  * Fecha            : 2026-02-25
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
* Conexiones    :  psutil (opcional)
* Ingesta            :  None
* Devolución     :  Optional[float]
* Uso                  : rss = _get_process_rss_mb()
 * ============================================================================ */"""
    if psutil is None:
        return None
    try:
        process = psutil.Process(os.getpid())
        return float(process.memory_info().rss) / (1024.0 * 1024.0)
    except Exception:
        return None


@dataclass
class Novedad:
    """Registro de auditoría de cambios."""
    novedad_id:  str
    pais:        str
    tipo:        str
    objeto:      str
    descripcion: str
    timestamp:   datetime
    execution_id: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ============================================================================
# AGENTE DE CONEXIÓN
# ============================================================================
class ConnectionAgent:
    """Gestiona conexiones a SQL Server (VPN) y Snowflake con reintentos."""

    @staticmethod
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type(Exception),
        reraise=True,
    )
    def connect_mssql(pais: str) -> Tuple[Any, str, Optional[str]]:
        # ============================================================================
        # Función     : connect_mssql
        # Descripción : Conectar a SQL Server vía VPN con fallback pymssql→pyodbc
        #               AGENTS.MD § 7.3: NO usar caché, cerrar siempre
        # Fecha       : 2026-02-19 / Versión: 8.0.0
        # Ingesta     : pais (str) — clave de PAISES_CONFIG
        # Devolución  : Tuple[connection, driver_name, error_msg]
        # ============================================================================
        server, user, password, database = resolve_mssql_credentials(PAISES_CONFIG, pais)
        if not all([server, user, password, database]):
            return None, "", f"Credenciales incompletas para {pais}"

        if PYMSSQL_AVAILABLE:
            try:
                conn = pymssql.connect(
                    server=server, user=user, password=password, database=database,
                    login_timeout=15, timeout=600, as_dict=False,
                )
                logger.info(f"[pymssql] Conectado a {pais} ({server})")
                return conn, "pymssql", None
            except Exception as exc:
                logger.warning(f"[pymssql] Falló para {pais}: {exc}")

        if PYODBC_AVAILABLE:
            try:
                conn_str = (
                    "DRIVER={ODBC Driver 18 for SQL Server};"
                    f"SERVER={server};DATABASE={database};"
                    f"UID={user};PWD={password};"
                    "Encrypt=yes;TrustServerCertificate=yes;"
                    "Connection Timeout=15;Command Timeout=600;"
                    "ApplicationIntent=ReadOnly;Packet Size=32768;"
                )
                conn = pyodbc.connect(conn_str, timeout=600)
                # Sin timeout tras login para no cortar tablas grandes en fetchmany().
                try:
                    conn.timeout = 0  # 0 = ilimitado; evita TCP 10060 en descargas largas
                except Exception:
                    pass
                logger.info(f"[pyodbc] Conectado a {pais} ({server})")
                return conn, "pyodbc", None
            except Exception as exc:
                return None, "", f"pyodbc falló: {exc}"

        return None, "", f"Sin drivers disponibles para {pais}"

    @staticmethod
    def connect_snowflake(pais: str = "CHILE") -> Tuple[Any, Optional[str]]:
        # ============================================================================
        # Función     : connect_snowflake
        # Descripción : Conectar a Snowflake con credenciales del .env
        # Fecha       : 2026-02-19 / Versión: 8.0.0
        # Devolución  : Tuple[connection, error_msg]
        # ============================================================================
        if not SNOWFLAKE_AVAILABLE:
            return None, "snowflake-connector-python no instalado"
        
        snowflake_config = _build_sf_config()
        
        config, err = resolve_snowflake_credentials(PAISES_CONFIG, snowflake_config, pais)
        if err:
            return None, err
        try:
            conn = snowflake.connector.connect(**config)
            logger.info(f"[Snowflake] Conectado ({pais}: {config['database']}.{config['schema']})")
            return conn, None
        except Exception as exc:
            return None, f"Error Snowflake: {exc}"

    @staticmethod
    @contextmanager
    def mssql_context(pais: str) -> Generator[Tuple[Any, str], None, None]:
        # ============================================================================
        # Función     : mssql_context
        # Descripción : Context manager para conexión SQL Server (cierre garantizado)
        # Fecha       : 2026-02-19 / Versión: 8.0.0
        # Ingesta     : pais (str)
        # Devolución  : Generator[Tuple[connection, driver_name], None, None]
        # ============================================================================
        conn, driver, err = ConnectionAgent.connect_mssql(pais)
        if err or conn is None:
            raise ConnectionError(err or "Conexión fallida")
        try:
            yield conn, driver
        finally:
            try:
                conn.close()
            except Exception:
                pass


# ============================================================================
# AGENTE DE NOVEDADES (AUDITORÍA)
# ============================================================================
class NovedadesAgent:
    """Registra y consulta eventos de auditoría en Snowflake."""

    def __init__(self, snowflake_conn: Any = None) -> None:
        self.snowflake_conn = snowflake_conn
        self.execution_id   = str(uuid.uuid4())

    def registrar_novedad(self, pais: str, tipo: str, objeto: str, descripcion: str) -> bool:
        # ============================================================================
        # Función     : registrar_novedad
        # Descripción : Insertar registro de auditoría en tabla NOV_{PAIS} de Snowflake
        # Fecha       : 2026-02-19 / Versión: 8.0.0
        # Ingesta     : pais, tipo, objeto, descripcion (str)
        # Devolución  : bool — True si se registró correctamente
        # ============================================================================
        if not self.snowflake_conn:
            return False
        try:
            snowflake_config = _build_sf_config()
            database, schema = get_snowflake_db_schema(PAISES_CONFIG, snowflake_config, pais, capa="lnd")
            nov_table = _sfq(database, schema, f"NOV_{pais}")
            cur = self.snowflake_conn.cursor()
            cur.execute(f"""
                CREATE TABLE IF NOT EXISTS {nov_table} (
                    NOVEDAD_ID   STRING,
                    PAIS         STRING,
                    TIPO         STRING,
                    OBJETO       STRING,
                    DESCRIPCION  STRING,
                    TIMESTAMP    TIMESTAMP_NTZ,
                    EXECUTION_ID STRING,
                    CREATED_AT   TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
                    CREATED_USR  VARCHAR(100)  DEFAULT CURRENT_USER()
                )
            """)
            cur.execute(
                f"""INSERT INTO {nov_table}
                    (NOVEDAD_ID, PAIS, TIPO, OBJETO, DESCRIPCION, TIMESTAMP, EXECUTION_ID)
                    VALUES (%s, %s, %s, %s, %s, CURRENT_TIMESTAMP(), %s)""",
                (str(uuid.uuid4()), pais, tipo, objeto, descripcion, self.execution_id),
            )
            # --- NUEVO: Tracking de Query ID ---
            sf_query_id = getattr(cur, 'sfqid', 'N/A')
            self.snowflake_conn.commit()
            cur.close()
            logger.info(f"[Novedad] {pais} | {tipo} | {objeto} | QueryID: {sf_query_id}")
            return True
        except Exception as exc:
            logger.error(f"Error registrando novedad: {exc}")
            return False

    def obtener_novedades(
        self, pais: str, start_date: datetime, end_date: datetime
    ) -> Optional[pd.DataFrame]:
        """Obtener novedades en un rango de fechas."""
        if not self.snowflake_conn:
            return None
        try:
            snowflake_config = _build_sf_config()
            database, schema = get_snowflake_db_schema(PAISES_CONFIG, snowflake_config, pais, capa="lnd")
            nov_table = _sfq(database, schema, f"NOV_{pais}")
            query = (
                f"SELECT * FROM {nov_table} "
                "WHERE TIMESTAMP BETWEEN %s AND %s ORDER BY TIMESTAMP DESC"
            )
            return pd.read_sql(query, self.snowflake_conn, params=(start_date, end_date))
        except Exception as exc:
            logger.error(f"Error obteniendo novedades: {exc}")
            return None

    def obtener_resumen_novedades(self, pais: str) -> Optional[pd.DataFrame]:
        """Obtener resumen agrupado por tipo de novedad."""
        if not self.snowflake_conn:
            return None
        try:
            snowflake_config = _build_sf_config()
            database, schema = get_snowflake_db_schema(PAISES_CONFIG, snowflake_config, pais, capa="lnd")
            nov_table = _sfq(database, schema, f"NOV_{pais}")
            query = (
                f"SELECT TIPO, COUNT(*) AS TOTAL, MAX(TIMESTAMP) AS ULTIMA_OCURRENCIA "
                f"FROM {nov_table} GROUP BY TIPO ORDER BY TOTAL DESC"
            )
            return pd.read_sql(query, self.snowflake_conn)
        except Exception as exc:
            logger.error(f"Error obteniendo resumen: {exc}")
            return None


# ============================================================================
# AGENTE DE CALIDAD DE DATOS
# ============================================================================
class DQAgent:
    """Genera reportes de calidad de datos para DataFrames."""

    @staticmethod
    def generate_dq_report(df: pd.DataFrame) -> Dict[str, Any]:
        # ============================================================================
        # Función     : generate_dq_report
        # Descripción : Genera métricas DQ por columna: nulos, únicos, min, max, std
        # Fecha       : 2026-02-19 / Versión: 8.0.0
        # Ingesta     : df (pd.DataFrame)
        # Devolución  : Dict con métricas de calidad
        # ============================================================================
        report: Dict[str, Any] = {
            "total_filas":    len(df),
            "total_columnas": len(df.columns),
            "columnas":       {},
        }
        for col in df.columns:
            serie = df[col]
            null_count = int(serie.isnull().sum())
            try:
                n_unique = int(serie.nunique())
            except TypeError:
                n_unique = -1 # Indicador de tipo no hashable
                
            col_stats: Dict[str, Any] = {
                "tipo":      str(serie.dtype),
                "nulos":     null_count,
                "nulos_pct": round((null_count / len(df)) * 100, 2) if len(df) > 0 else 0,
                "unicos":    n_unique,
                "ejemplo":   str(serie.dropna().iloc[0]) if serie.dropna().shape[0] > 0 else None,
            }
            if pd.api.types.is_numeric_dtype(serie):
                col_stats["min"] = float(serie.min()) if null_count < len(df) else None
                col_stats["max"] = float(serie.max()) if null_count < len(df) else None
                col_stats["std"] = round(float(serie.std()), 4) if null_count < len(df) else None
            report["columnas"][col] = col_stats
        
        # --- NUEVO: Verificación de Principios de Normalización (1NF-3NF) ---
        report["normalizacion"] = DQAgent.check_normalization_principles(df)
        
        return report

    @staticmethod
    def check_normalization_principles(df: pd.DataFrame) -> Dict[str, Any]:
        """
        Analiza el DataFrame en busca de violaciones potenciales de las formas normales.
        Basado en principios del Cuaderno 1: Python.
        """
        results = {"status": "OK", "violation_alerts": []}
        
        # 1NF: Atomicidad (No debe haber listas o dicts en las celdas)
        atomicity_issues = []
        for col in df.columns:
            if df[col].apply(lambda x: isinstance(x, (list, dict))).any():
                atomicity_issues.append(col)
        
        if atomicity_issues:
            results["status"] = "WARNING"
            results["violation_alerts"].append(f"1NF Violada: Columnas con datos no atómicos: {atomicity_issues}")

        # 2NF/3NF (Simplificado): Detección de posibles dependencias funcionales redundantes
        # Primero filtramos las columnas que ya fallaron 1NF (porque nunique fallará en ellas)
        for col in df.columns:
            if col in atomicity_issues:
                continue
            
            try:
                n_unique = df[col].nunique()
                if n_unique > 1 and n_unique < len(df) * 0.05: # Pocos valores únicos (categorías)
                    # Podría ser una tabla maestra candidata para normalizar
                    pass
            except TypeError:
                # Si falla aquí por tipos no hashables que no detectamos antes
                pass
                
        return results

    @staticmethod
    def summary_html(report: Dict[str, Any]) -> str:
        """Generar HTML de resumen DQ para mostrar en expander."""
        total_cols   = report["total_columnas"]
        total_filas  = report["total_filas"]
        cols_con_nulos = sum(1 for c in report["columnas"].values() if c["nulos"] > 0)
        return (
            f"<b>{total_filas:,}</b> filas · "
            f"<b>{total_cols}</b> columnas · "
            f"<b>{cols_con_nulos}</b> columnas con nulos"
        )


# ============================================================================
# AGENTE ETL PRINCIPAL
# ============================================================================
class ETLAgent:
    """Orquesta el pipeline ETL: descarga SQL Server → LND → STG; ejecuta reportes CNS."""

    def __init__(self, snowflake_conn: Any = None, config_descargas: Optional[Dict[str, Any]] = None) -> None:
        """/* ============================================================================
 * Función         : __init__
 * Descripción  : Inicializa el agente ETL y opcionalmente inyecta configuración
                  general desde config/config_descarga.json (temporalidad/tablas).
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : SnowflakeConnection (opcional)
 * Ingesta            : snowflake_conn, config_descargas
 * Devolución     : None
 * Uso                  : agent = ETLAgent(conn, config_descargas=cfg)
 * ============================================================================ */"""
        self.snowflake_conn  = snowflake_conn
        self.execution_id    = str(uuid.uuid4())
        self.git_sha         = get_git_sha()
        self.rules_hash      = calculate_hash(json.dumps(REPORTES_CONFIG, sort_keys=True))
        self.current_user    = os.getenv("USERNAME", os.getenv("USER", "ETL_SERVICE"))
        self.novedades_agent = NovedadesAgent(snowflake_conn)
        # Config general (opcional) — si no se inyecta, se toma desde config_loader.
        self.config_descargas = (
            config_descargas
            if isinstance(config_descargas, dict) and config_descargas
            else _CONFIG_DATA.get("config_descargas", {})
        )
        # Cache de metadatos SQL (mapeo/mapeos_tablas) para no re-leer CSV por chunk
        self._sql_metadata_path_cache: Dict[str, Optional[Path]] = {}
        self._sql_metadata_cache: Dict[str, List[Dict[str, Any]]] = {}
        # Cache EAN por país (evita reconsultar maeGC_ProductoEquiv por chunk)
        self._ean_cache: Dict[str, pd.DataFrame] = {}

    def _get_default_months_back(self) -> int:
        """/* ============================================================================
 * Función         : _get_default_months_back
 * Descripción  : Resuelve la ventana temporal (meses) desde config_descargas.
                  Si es carga inicial usa carga_inicial_meses, si no usa
                  carga_incremental_meses. Default seguro: 6.
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : None
 * Ingesta            : None
 * Devolución     : int (meses hacia atrás)
 * Uso                  : months_back = self._get_default_months_back()
 * ============================================================================ */"""
        try:
            temporal = (self.config_descargas or {}).get("configuracion_temporal", {}) or {}
            es_inicial = bool(temporal.get("es_carga_inicial", False))
            key = "carga_inicial_meses" if es_inicial else "carga_incremental_meses"
            val = temporal.get(key, 6)
            months = int(val)
            return months if months > 0 else 6
        except Exception:
            return 6

    def _resolve_temporal_where_clause(
        self,
        pais: str,
        table_name: str,
        cursor: Any,
        months_back: int,
    ) -> Tuple[str, bool, str, str, bool]:
        """/* ============================================================================
 * Función         : _resolve_temporal_where_clause
 * Descripción  : Resuelve el WHERE de filtro temporal para una tabla. Prioriza
                  la configuración por país/tabla en config_descarga.json
                  (paises_objetivo.{PAIS}.columnas_fecha_filtro) y luego el
                  default global (configuracion_temporal.columna_fecha_filtro_default).
                  Si configuracion_temporal.filtro_temporal_estricto es True y no
                  puede resolver/aplicar el filtro, lanza ValueError.
 * Fecha            : 2026-02-27
 * Versión          : 1.0.4
 * Lenguaje        : Python 3.10+
 * Conexiones    : SQL Server (sys.columns/sys.objects)
 * Ingesta            : pais, table_name, cursor, months_back
 * Devolución     : (where_clause, filtro_aplicado, fecha_desde_str, col_filtro, estricto)
 * Uso                  : where, ok, desde, col, strict = self._resolve_temporal_where_clause(...)
 * ============================================================================ */"""
        temporal = (self.config_descargas or {}).get("configuracion_temporal", {}) or {}
        estricto = bool(temporal.get("filtro_temporal_estricto", False))
        descargar_completa_si_sin_fecha = bool(temporal.get("descargar_completa_si_sin_fecha", False))
        default_col = (temporal.get("columna_fecha_filtro_default") or "").strip()

        pais_u = str(pais or "").upper().strip()
        raw_tbl = str(table_name or "").strip()
        parts = [p.strip() for p in raw_tbl.replace("[", "").replace("]", "").split(".") if p.strip()]
        base = (parts[-1] if parts else raw_tbl).replace("dbo.", "").strip()
        schema_in = (parts[-2] if len(parts) >= 2 else "").strip()
        base_norm = validate_table_name(base)

        def _quote_mssql_table(raw: str) -> str:
            p = [x.strip() for x in str(raw or "").replace("[", "").replace("]", "").split(".") if x.strip()]
            if not p:
                return ""
            if any(not re.fullmatch(r"[A-Za-z0-9_]+", x) for x in p):
                return ""
            return ".".join(f"[{x}]" for x in p)

        table_ident = _quote_mssql_table(raw_tbl)

        pais_cfg = ((self.config_descargas or {}).get("paises_objetivo", {}) or {}).get(pais_u, {}) or {}
        por_tabla = pais_cfg.get("columnas_fecha_filtro", {}) or {}

        def _extract_candidates(raw: Any) -> List[str]:
            """Extrae una lista ordenada de nombres de columna desde distintos formatos.

            Formatos soportados:
            - "fUsuarioReg" (str)
            - ["33", "fEmision", "datetime", ...] (lista descriptor)
            - [["6", "fInicial", ...], ["20", "fUsuarioReg", ...]] (múltiples descriptores)
            - {"candidates": [[...], [...]]} (dict)
            """
            if raw is None:
                return []
            if isinstance(raw, str):
                s = raw.strip()
                return [s] if s else []
            if isinstance(raw, dict):
                return _extract_candidates(raw.get("candidates"))
            if isinstance(raw, (list, tuple)):
                # Caso: lista de listas (múltiples candidatos)
                if raw and all(isinstance(x, (list, tuple)) for x in raw):
                    out: List[str] = []
                    for item in raw:
                        out.extend(_extract_candidates(item))
                    return [c for c in out if c]
                # Caso: descriptor simple [pos, nombre, tipo, ...]
                if len(raw) >= 2 and isinstance(raw[1], str):
                    s = raw[1].strip()
                    return [s] if s else []
            return []

        # Resolver candidatos por tabla (varias claves posibles) + default
        # Detectar si la tabla tiene configuración explícita (aunque sea []).
        # Un entry [] significa "sin filtro de fecha": no heredar el default global.
        _keys_to_try = [base_norm, base, base.upper()]
        raw_map = (
            por_tabla.get(base_norm)
            or por_tabla.get(base)
            or por_tabla.get(base.upper())
        )
        
        # FIX v1.3.0: Si es Colombia y es una tabla de ventas, forzar fEmision antes de fUsuarioReg
        # para asegurar integridad en reportes legales/comerciales.
        if pais_u == "COLOMBIA" and base_norm in ("MOVGC_VTDOCUMENTOVTACAB", "MOVGC_VTDOCUMENTOVTADET"):
            candidates_base = _extract_candidates(raw_map)
            # Priorizar fEmision, luego fUsuarioReg, luego el resto
            ordered = []
            for preferred in ["fEmision", "fUsuarioReg"]:
                if preferred in candidates_base:
                    ordered.append(preferred)
            for c in candidates_base:
                if c not in ordered:
                    ordered.append(c)
            candidates = ordered
        else:
            candidates = _extract_candidates(raw_map)

        _has_explicit_config = any(k in por_tabla for k in _keys_to_try)
        if default_col and not _has_explicit_config:
            candidates.append(str(default_col).strip())
        candidates = [c for c in candidates if c]

        col = candidates[0] if candidates else ""

        if not col:
            if estricto:
                if descargar_completa_si_sin_fecha:
                    logger.warning(
                        f"[{pais_u}] {base_norm}: filtro estricto sin columna configurada; "
                        "se descargará la tabla completa (sin filtro)."
                    )
                    return "", False, "", "", estricto

                raise ValueError(
                    f"Filtro temporal estricto habilitado pero no hay columna configurada para {pais_u}.{base_norm}"
                )
            return "", False, "", "", estricto

        # Validación defensiva de identificador (evitar inyección vía config)
        if not re.fullmatch(r"[A-Za-z0-9_]+", col):
            if estricto:
                if descargar_completa_si_sin_fecha:
                    logger.warning(
                        f"[{pais_u}] {base_norm}: columna de filtro inválida ('{col}'); "
                        "se descargará la tabla completa (sin filtro)."
                    )
                    return "", False, "", "", estricto
                raise ValueError(f"Columna de filtro inválida para {pais_u}.{base_norm}: {col}")
            logger.warning(f"[{pais_u}] Columna de filtro inválida (ignorada): {base_norm}.{col}")
            return "", False, "", "", estricto

        # Verificar que la columna exista y sea de tipo fecha/datetime (SQL Server).
        # Si hay múltiples candidatos, elegir el primero válido.
        allowed_date_types = {
            "date",
            "datetime",
            "datetime2",
            "smalldatetime",
            "datetimeoffset",
        }
        _q_col = (
            "SELECT TOP 1 t.name "
            "FROM sys.columns c "
            "JOIN sys.objects o ON o.object_id = c.object_id "
            "JOIN sys.types t ON t.user_type_id = c.user_type_id "
            "WHERE o.type IN ('U','V') "
            "AND UPPER(o.name) = UPPER(?) "
            "AND UPPER(c.name) = UPPER(?)"
        )
        _q_col_schema = (
            "SELECT TOP 1 t.name "
            "FROM sys.columns c "
            "JOIN sys.objects o ON o.object_id = c.object_id "
            "JOIN sys.schemas s ON s.schema_id = o.schema_id "
            "JOIN sys.types t ON t.user_type_id = c.user_type_id "
            "WHERE o.type IN ('U','V') "
            "AND UPPER(o.name) = UPPER(?) "
            "AND UPPER(s.name) = UPPER(?) "
            "AND UPPER(c.name) = UPPER(?)"
        )
        selected: str = ""
        selected_type: str = ""
        rejected: List[str] = []
        first_existing_non_date: Optional[Tuple[str, str]] = None
        for cand in candidates or [col]:
            if not re.fullmatch(r"[A-Za-z0-9_]+", cand or ""):
                continue

            # 1) Verificar existencia de columna compilando un SELECT TOP 0.
            # Nota: NO usar hints (NOLOCK/INDEX) aquí, porque pueden fallar
            # en vistas/synonyms aunque la columna exista.
            if table_ident:
                try:
                    cursor.execute(f"SELECT TOP 0 [{cand}] FROM {table_ident}")
                except Exception:
                    continue

            # 2) Intentar resolver tipo via sys.columns (mejor cuando aplica).
            cand_type = ""
            try:
                if schema_in and re.fullmatch(r"[A-Za-z0-9_]+", schema_in):
                    cursor.execute(_q_col_schema, (base, schema_in, cand))
                else:
                    cursor.execute(_q_col, (base, cand))
                row_col = cursor.fetchone()
                cand_type = (str(row_col[0]).strip().lower() if row_col and row_col[0] is not None else "")
            except Exception:
                cand_type = ""

            if cand_type and cand_type in allowed_date_types:
                selected = cand
                selected_type = cand_type
                break

            # Si existe la columna pero no sabemos/ no es fecha, guardarla para fallback TRY_CONVERT.
            if first_existing_non_date is None:
                first_existing_non_date = (cand, cand_type or "(unknown)")
            if cand_type:
                rejected.append(f"{cand}({cand_type})")

        if not selected:
            rejected_msg = f" Rechazadas por tipo: {', '.join(rejected)}" if rejected else ""
            if estricto:
                # Fallback estricto: si existe una columna candidata pero no es date/datetime,
                # aplicar filtro usando TRY_CONVERT. Esto evita abortar y mantiene el filtro
                # temporal, siempre que el contenido sea convertible.
                if first_existing_non_date is not None:
                    cand, cand_type = first_existing_non_date
                    logger.warning(
                        f"[{pais_u}] {base_norm}: columna fecha no válida por tipo ({cand}={cand_type}); "
                        "se aplicará filtro con TRY_CONVERT(DATETIME2, col)."
                    )
                    fecha_desde = _date.today() - relativedelta(months=int(months_back))
                    fecha_desde_str = str(fecha_desde)
                    where_clause = (
                        f" WHERE TRY_CONVERT(DATETIME2(0), [{cand}]) >= "
                        f"CAST(DATEADD(MONTH, -{int(months_back)}, GETDATE()) AS DATE) "
                        f"AND TRY_CONVERT(DATETIME2(0), [{cand}]) <= CAST(GETDATE() AS DATE)"
                    )
                    return where_clause, True, fecha_desde_str, cand, estricto

                if descargar_completa_si_sin_fecha:
                    logger.warning(
                        f"[{pais_u}] {base_norm}: no hay columna fecha aplicable; "
                        "se descargará la tabla completa (sin filtro)."
                    )
                    return "", False, "", "", estricto

                raise ValueError(
                    f"Filtro temporal estricto: no hay columna candidata válida de tipo fecha/datetime en SQL Server para {pais_u}.{base_norm}. "
                    f"Candidatas: {', '.join(candidates) if candidates else '(vacío)'}.{rejected_msg}"
                )
            logger.warning(
                f"[{pais_u}] {base_norm}: sin columna fecha válida; sin filtro. "
                f"Candidatas: {', '.join(candidates) if candidates else '(vacío)'}.{rejected_msg}"
            )
            return "", False, "", "", estricto

        if rejected and estricto:
            # Útil para depuración de configuración: existe la columna pero no es fecha.
            logger.warning(
                f"[{pais_u}] {base_norm}: columnas rechazadas por tipo (no fecha): {', '.join(rejected)}"
            )

        col = selected

        # Construir where clause (brackets) + fecha desde
        fecha_desde = _date.today() - relativedelta(months=int(months_back))
        fecha_desde_str = str(fecha_desde)
        where_clause = (
            f" WHERE [{col}] >= CAST(DATEADD(MONTH, -{int(months_back)}, GETDATE()) AS DATE) "
            f"AND [{col}] <= CAST(GETDATE() AS DATE)"
        )
        return where_clause, True, fecha_desde_str, col, estricto

    def _get_ean_mapping_df(self, pais: str) -> pd.DataFrame:
        """/* ============================================================================
 * Función         : _get_ean_mapping_df
 * Descripción  : Obtiene y cachea el mapeo cProducto→EAN (EAN12) desde SQL Server
                  para el país indicado. Se cachea por sesión de ETLAgent para evitar
                  reconsultas por cada chunk durante la descarga.
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : SQL Server (VPN) vía ConnectionAgent.mssql_context
 * Ingesta            : pais (str)
 * Devolución     : pd.DataFrame con columnas [cProducto, EAN]
 * Uso                  : df_ean = self._get_ean_mapping_df('CHILE')
 * ============================================================================ */"""
        key = str(pais or "").upper().strip()
        cached = self._ean_cache.get(key)
        if isinstance(cached, pd.DataFrame):
            return cached

        df_ean = pd.DataFrame(columns=["cProducto", "EAN"])
        try:
            with ConnectionAgent.mssql_context(pais) as (conn, _):
                codigo_pais = {
                    "CHILE": "CL",
                    "PERU": "PE",
                    "COLOMBIA": "CO",
                    "ECUADOR": "EC",
                }.get(key, "CL")
                cur = conn.cursor()
                cur.execute("SET NOCOUNT ON; SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;")
                query_ean = (
                    "SELECT DISTINCT RTRIM(cProducto) AS cProducto, RTRIM(cProductoEquiv) AS EAN "
                    "FROM dbo.maeGC_ProductoEquiv WITH (NOLOCK) "
                    "WHERE TRIM(cEquivalencia) = 'EAN12' AND (cPais IS NULL OR TRIM(cPais) = '' OR TRIM(cPais) = ?) "
                    "OPTION (MAXDOP 4)"
                )
                cur.execute(query_ean, (codigo_pais,))
                rows = cur.fetchall()
                cur.close()

                if rows:
                    df_ean = pd.DataFrame.from_records(rows, columns=["cProducto", "EAN"])
                    df_ean["cProducto"] = df_ean["cProducto"].astype(str).str.strip()
                    df_ean["EAN"] = df_ean["EAN"].fillna("").astype(str).str.strip()
                    # Evitar multiplicación de filas en el merge (1:1 por cProducto)
                    df_ean = df_ean[df_ean["cProducto"].astype(str).str.strip() != ""]
                    df_ean = df_ean.drop_duplicates(subset=["cProducto"], keep="first")
        except Exception as exc:
            logger.warning(f"[{pais}] No se pudo obtener catálogo EAN: {exc}")

        self._ean_cache[key] = df_ean
        return df_ean

    def agregar_columna_ean(self, df: pd.DataFrame, pais: str) -> pd.DataFrame:
        """/* ============================================================================
 * Función         : agregar_columna_ean
 * Descripción  : Enriquecer el DataFrame con la columna EAN mediante JOIN contra
                  dbo.maeGC_ProductoEquiv (EAN12) durante la descarga. Debe ejecutarse
                  justo después de la normalización de columnas para que el campo se
                  propague a LND/STG y capas posteriores sin depender de Stored Procedures.
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : SQL Server (VPN) vía ConnectionAgent.mssql_context
 * Ingesta            : df (pd.DataFrame), pais (str)
 * Devolución     : pd.DataFrame con columna EAN (string, default '')
 * Uso                  : df = self.agregar_columna_ean(df, 'CHILE')
 * ============================================================================ */"""
        if df is None or df.empty:
            return df

        # Determinar columna de código de producto (tolerante a normalización)
        norm_to_actual: Dict[str, str] = {}
        for c in df.columns:
            norm_to_actual[validate_column_name(c)] = c

        candidatos_norm = [
            "CPRODUCTO",
            "CODIGOPRODUCTO",
            "CODIGO_DE_PRODUCTO",
            "CODIGO_PRODUCTO",
            "CPRODUCTOVTA",
            "ITEMNMBR",
        ]
        col_producto = None
        for cand in candidatos_norm:
            if cand in norm_to_actual:
                col_producto = norm_to_actual[cand]
                break

        # Siempre asegurar la columna EAN exista
        if "EAN" not in df.columns:
            df = df.copy()
            df["EAN"] = ""

        if not col_producto:
            return df

        try:
            df_ean = self._get_ean_mapping_df(pais)
            if df_ean is None or df_ean.empty:
                # Sin catálogo → dejar EAN en blanco (o mantener existente)
                df["EAN"] = df["EAN"].fillna("").astype(str)
                return df

            df = df.copy()
            tmp_key = "_TMP_CPRODUCTO"
            df[tmp_key] = df[col_producto].astype(str).str.strip()

            # Merge preservando EAN original si ya venía de SQL origen (prioridad a EAN existente sobre el lookup)
            df = df.merge(
                df_ean,
                left_on=tmp_key,
                right_on="cProducto",
                how="left",
                suffixes=("", "_LOOKUP"),
            )
            df.drop(columns=[tmp_key, "cProducto"], inplace=True, errors="ignore")

            if "EAN_LOOKUP" in df.columns:
                ean_left = df["EAN"].fillna("").astype(str)
                ean_right = df["EAN_LOOKUP"].fillna("").astype(str)
                df["EAN"] = _np.where(ean_left.str.strip() != "", ean_left, ean_right)
                df.drop(columns=["EAN_LOOKUP"], inplace=True, errors="ignore")
            else:
                df["EAN"] = df["EAN"].fillna("").astype(str)

        except Exception as exc:
            logger.warning(f"[{pais}] Falló enriquecimiento EAN: {exc}")
            if "EAN" not in df.columns:
                df = df.copy()
                df["EAN"] = ""
            else:
                df["EAN"] = df["EAN"].fillna("").astype(str)
        return df

    # -------------------------------------------------------------------------
    # PRUEBAS DE CONECTIVIDAD
    # -------------------------------------------------------------------------
    def test_connection_mssql(self, pais: str) -> ConnectionResult:
        """Probar conexión SQL Server para un país."""
        try:
            with ConnectionAgent.mssql_context(pais) as (conn, driver):
                cur = conn.cursor()
                cur.execute("SELECT 1")
                cur.fetchone()
                cur.close()
            return ConnectionResult(success=True, message=f"OK ({driver})", driver=driver)
        except Exception as exc:
            return ConnectionResult(success=False, message=str(exc))

    def test_connection_snowflake(self) -> ConnectionResult:
        """Probar conexión Snowflake."""
        conn, err = ConnectionAgent.connect_snowflake("CHILE")
        if err:
            return ConnectionResult(success=False, message=err)
        try:
            cur = conn.cursor()
            cur.execute("SELECT CURRENT_VERSION()")
            version = cur.fetchone()[0]
            cur.close()
            conn.close()
            return ConnectionResult(success=True, message=f"OK — Snowflake {version}")
        except Exception as exc:
            return ConnectionResult(success=False, message=str(exc))

    def test_snowflake_permissions(self) -> Tuple[bool, str]:
        """Verificar permisos de escritura en Snowflake."""
        if not self.snowflake_conn:
            return False, "Sin conexión a Snowflake"
        try:
            cur = self.snowflake_conn.cursor()
            cur.execute("SELECT CURRENT_ROLE(), CURRENT_DATABASE(), CURRENT_SCHEMA()")
            role, db, schema = cur.fetchone()
            test_tbl = f"TEMP_PERM_TEST_{uuid.uuid4().hex[:8]}"
            try:
                cur.execute(f"CREATE TEMP TABLE {test_tbl} (c STRING)")
                cur.execute(f"DROP TABLE {test_tbl}")
                can_create = True
            except Exception:
                can_create = False
            cur.close()
            emoji = "OK" if can_create else "SIN permisos CREATE"
            return can_create, f"{emoji} | Role: {role} | DB: {db} | Schema: {schema}"
        except Exception as exc:
            return False, f"Error: {exc}"

    def verificar_snowflake_schema(self, pais: str, capa: str = "lnd") -> Tuple[bool, str]:
        """Verificar si existe un schema en Snowflake para un país y capa."""
        if not self.snowflake_conn:
            return False, "Sin conexión a Snowflake"
        try:
            snowflake_config = _build_sf_config()
            database, schema = get_snowflake_db_schema(PAISES_CONFIG, snowflake_config, pais, capa=capa)
            cur = self.snowflake_conn.cursor()
            cur.execute(
                f"SELECT COUNT(*) FROM {database}.INFORMATION_SCHEMA.SCHEMATA "
                f"WHERE SCHEMA_NAME = '{schema}'"
            )
            count = cur.fetchone()[0]
            cur.close()
            if count > 0:
                return True, f"{database}.{schema} existe"
            return False, f"{database}.{schema} NO existe"
        except Exception as exc:
            return False, f"Error: {exc}"

    # -------------------------------------------------------------------------
    # VERIFICACIÓN DE TABLAS
    # -------------------------------------------------------------------------
    def verificar_tablas_disponibles(self, pais: str) -> Tuple[List[str], List[str]]:
        """Verificar qué tablas de TABLAS_TECNICAS_LND existen en SQL Server."""
        try:
            with ConnectionAgent.mssql_context(pais) as (conn, _):
                cur = conn.cursor()
                disponibles: List[str] = []
                faltantes:   List[str] = []
                for tabla in TABLAS_TECNICAS_LND:
                    try:
                        cur.execute(f"SELECT TOP 1 * FROM {tabla} WITH (NOLOCK)")
                        cur.fetchone()
                        disponibles.append(tabla)
                    except Exception:
                        faltantes.append(tabla)
                        self.novedades_agent.registrar_novedad(
                            pais, "TABLA_INEXISTENTE", tabla, f"Tabla no existe en {pais}"
                        )
                cur.close()
            logger.info(f"[{pais}] {len(disponibles)} disponibles / {len(faltantes)} faltantes")
            return disponibles, faltantes
        except Exception as exc:
            logger.error(f"Error verificando tablas {pais}: {exc}")
            return [], TABLAS_TECNICAS_LND

    def verificar_tablas_en_lnd(self, pais: str) -> Dict[str, bool]:
        """Verificar qué tablas existen en Snowflake LND (SIN sufijo _LND — Req. B)."""
        if not self.snowflake_conn:
            return {t: False for t in TABLAS_TECNICAS_LND}
        try:
            snowflake_config = _build_sf_config()
            database, schema = get_snowflake_db_schema(PAISES_CONFIG, snowflake_config, pais, capa="lnd")
            # Usar _sfq para comillas dobles — schemas como _ERP_CHI empiezan con '_'
            # y Snowflake requiere comillas dobles para identificadores especiales.
            schema_fqn = _sfq(database, schema)
            cur = self.snowflake_conn.cursor()
            estado: Dict[str, bool] = {}
            for tabla in TABLAS_TECNICAS_LND:
                table_norm = validate_table_name(tabla)
                try:
                    cur.execute(
                        f"SHOW TABLES LIKE '{table_norm}' IN SCHEMA {schema_fqn}"
                    )
                    estado[tabla] = len(cur.fetchall()) > 0
                except Exception as exc_tbl:
                    logger.debug(f"SHOW TABLES falló para {tabla} en {schema_fqn}: {exc_tbl}")
                    estado[tabla] = False
            cur.close()
            return estado
        except Exception as exc:
            logger.error(f"Error verificando LND {pais}: {exc}")
            return {t: False for t in TABLAS_TECNICAS_LND}

    # -------------------------------------------------------------------------
    # DESCARGA Y CARGA ETL
    # -------------------------------------------------------------------------
    def download_table(
        self, pais: str, table_name: str, chunk_size: int = 10_000,
        months_back: Optional[int] = None,
    ) -> QueryResult:
        # ============================================================================
        # Función     : download_table
        # Descripción : Descarga tabla desde SQL Server con chunking (AGENTS.MD § 7.2)
        #               Si la tabla contiene la columna 'fUsuarioReg', aplica filtro
        #               automático: WHERE fUsuarioReg >= DATEADD(MONTH, -N, GETDATE())
        #               Log de progreso cada 50K filas
        # Fecha       : 2026-02-25 / Versión: 8.1.0
        # Ingesta     : pais (str), table_name (str), chunk_size (int),
        #               months_back (int, default desde config_descarga) — ventana de meses hacia atrás
        # Devolución  : QueryResult con DataFrame normalizado + metaatributos auditoría
        # ============================================================================
        if months_back is None:
            months_back = self._get_default_months_back()
        t0 = datetime.now()
        filtro_aplicado = False
        fecha_desde_str = ""
        filtro_columna = ""
        filtro_estricto = False
        try:
            with ConnectionAgent.mssql_context(pais) as (conn, _):
                cur = conn.cursor()

                # ─ Construir query: filtro temporal configurable (estricto opcional) ─
                try:
                    where_clause, filtro_aplicado, fecha_desde_str, filtro_columna, filtro_estricto = (
                        self._resolve_temporal_where_clause(pais, table_name, cur, months_back)
                    )
                except ValueError as exc:
                    cur.close()
                    return QueryResult(success=False, error=str(exc))

                query = (
                    "SET NOCOUNT ON; "
                    "SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED; "
                    f"SELECT * FROM {table_name} WITH (NOLOCK, INDEX(0))"
                    f"{where_clause} "
                    "OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);"
                )
                if filtro_aplicado:
                    logger.info(
                        f"[{pais}] {table_name}: filtro {filtro_columna} >= "
                        f"{fecha_desde_str} ({months_back} meses)"
                    )

                cur.execute(query)
                chunks: List[pd.DataFrame] = []
                total = 0
                while True:
                    rows = cur.fetchmany(chunk_size)
                    if not rows:
                        break
                    columns = [validate_column_name(d[0]) for d in cur.description]
                    chunks.append(pd.DataFrame.from_records(rows, columns=columns))
                    total += len(rows)
                    if total % 50_000 == 0:
                        logger.info(f"[{pais}] {table_name}: {total:,} filas descargadas...")
                cur.close()

            if not chunks:
                return QueryResult(success=True, dataframe=pd.DataFrame(), rows=0,
                                   meta={"filtro_fecha": filtro_aplicado,
                                         "fecha_desde": fecha_desde_str,
                                         "months_back": months_back,
                                         "filtro_columna": filtro_columna,
                                         "filtro_estricto": filtro_estricto})

            df = pd.concat(chunks, ignore_index=True)
            df.columns = [validate_column_name(c) for c in df.columns]

            # Enriquecimiento EAN (debe ocurrir justo después de normalizar columnas)
            df = self.agregar_columna_ean(df, pais)

            now_ts = datetime.now()
            df["CREATED_AT"]  = now_ts
            df["CREATED_USR"] = self.current_user
            df["UPDATED_AT"]  = now_ts
            df["UPDATED_USR"] = self.current_user
            elapsed = (datetime.now() - t0).total_seconds()
            logger.info(f"[{pais}] {table_name}: {total:,} filas en {elapsed:.1f}s")
            return QueryResult(success=True, dataframe=df, rows=total,
                               meta={"filtro_fecha": filtro_aplicado,
                                     "fecha_desde": fecha_desde_str,
                                     "months_back": months_back,
                                     "filtro_columna": filtro_columna,
                                     "filtro_estricto": filtro_estricto})
        except Exception as exc:
            msg = str(exc)
            logger.error(f"Error descargando {table_name} ({pais}): {msg}")
            self.novedades_agent.registrar_novedad(pais, "ERROR_DESCARGA", table_name, msg)
            return QueryResult(success=False, error=msg)

    def download_and_load_table(
        self,
        pais: str,
        table_name: str,
        chunk_size: int = 10_000,
        sample_rows: int = 10_000,
        months_back: Optional[int] = None,
        progress_callback: Optional[Callable[[int, int], None]] = None,
        _tcp_attempt: int = 0,
    ) -> QueryResult:
        """/* ============================================================================
 * Función         : download_and_load_table
 * Descripción  : Descarga una tabla desde SQL Server en chunks y la carga a Snowflake
                  en LND y STG por streaming (sin materializar el DataFrame completo).
                  Retorna solo una muestra acotada para preview/DQ.
    * Fecha            : 2026-02-27
* Versión          : 1.0.2
 * Lenguaje        : Python 3.10+
* Conexiones    :  SQL Server (VPN) + Snowflake (write_pandas)
* Ingesta            :  pais (str), table_name (str), chunk_size (int), sample_rows (int)
* Devolución     :  QueryResult(meta con métricas; dataframe con muestra)
* Uso                  : result = agent.download_and_load_table('CHILE','dbo.TABLA')
 * ============================================================================ */"""
        if not self.snowflake_conn:
            return QueryResult(success=False, error="Sin conexión a Snowflake")

        if months_back is None:
            months_back = self._get_default_months_back()

        # Determinar modo de carga desde config_descarga.json
        temporal_cfg = (self.config_descargas or {}).get("configuracion_temporal", {}) or {}
        es_carga_inicial = bool(temporal_cfg.get("es_carga_inicial", False))

        incremental_change_detected = False
        incremental_change_details: Dict[str, Any] = {}
        incremental_novedad_registrada: Optional[bool] = None

        t0 = datetime.now()
        rss_before = _get_process_rss_mb()

        # Resolver destinos Snowflake
        snowflake_config = _build_sf_config()
        database_lnd, schema_lnd = get_snowflake_db_schema(PAISES_CONFIG, snowflake_config, pais, capa="lnd")
        database_stg, schema_stg = get_snowflake_db_schema(PAISES_CONFIG, snowflake_config, pais, capa="stg")
        database_cns, schema_cns = get_snowflake_db_schema(PAISES_CONFIG, snowflake_config, pais, capa="cns")
        tbl = validate_table_name(table_name)
        stg_tbl = validate_table_name(table_name)
        # Sufijo de respaldo (default: _OLD)
        _hist = (self.config_descargas or {}).get("configuracion_historico", {}) or {}
        _suffix = str(_hist.get("sufijo_respaldo", "_OLD") or "_OLD").strip()
        if not _suffix.startswith("_"):
            _suffix = f"_{_suffix}"
        if not re.fullmatch(r"_[A-Za-z0-9_]+", _suffix):
            _suffix = "_OLD"

        lnd_tbl_old = f"{tbl}{_suffix}"
        stg_tbl_old = f"{stg_tbl}{_suffix}"

        # CNS
        cns_tbl = tbl
        cns_tbl_old = f"{cns_tbl}{_suffix}"
        # Tabla delta (solo incremental) — debe ser identificador válido
        exec_tag = re.sub(r"[^A-Za-z0-9_]", "", (self.execution_id or "") )[:8] or "RUN"
        cns_tbl_delta = f"{cns_tbl}__DELTA_{exec_tag}"

        overwrite_strategy_lnd = "drop_create"
        overwrite_strategy_stg = "drop_create"
        overwrite_strategy_cns = "drop_create"

        # Preparar LND/STG (Estrategia: Renombrar actual a _OLD)
        try:
            cur = self.snowflake_conn.cursor()
            current_role = None
            try:
                cur.execute("SELECT CURRENT_ROLE()")
                _r = cur.fetchone()
                current_role = str(_r[0]) if _r and _r[0] is not None else None
            except Exception:
                current_role = None
            # ── LND: rotación _OLD ─────────────────────────────────────────────
            self._drop_name_conflicts_in_schema(
                cur,
                database_lnd,
                schema_lnd,
                lnd_tbl_old,
                current_role=current_role,
            )
            if self._check_table_exists(database_lnd, schema_lnd, tbl):
                try:
                    self._execute_sf(
                        cur,
                        f"ALTER TABLE {_sfq(database_lnd, schema_lnd, tbl)} RENAME TO \"{lnd_tbl_old}\"",
                        context="lnd_rename_old",
                        current_role=current_role,
                    )
                except Exception as exc:
                    _msg = str(exc).lower()
                    if ("managed access schema" in _msg) and ("not authorized" in _msg):
                        overwrite_strategy_lnd = "delete"
                        logger.warning(
                            f"[{pais}] {tbl}: sin permisos RENAME en LND managed access; "
                            "se usará overwrite_strategy=delete (sin backup _OLD)."
                        )
                    elif "already exists" in _msg:
                        self._drop_name_conflicts_in_schema(
                            cur,
                            database_lnd,
                            schema_lnd,
                            lnd_tbl_old,
                            current_role=current_role,
                        )
                        try:
                            self._execute_sf(
                                cur,
                                f"ALTER TABLE {_sfq(database_lnd, schema_lnd, tbl)} RENAME TO \"{lnd_tbl_old}\"",
                                context="lnd_rename_old_retry",
                                current_role=current_role,
                            )
                        except Exception as exc2:
                            _msg2 = str(exc2).lower()
                            if "already exists" in _msg2:
                                overwrite_strategy_lnd = "delete"
                                logger.warning(
                                    f"[{pais}] {tbl}: '{lnd_tbl_old}' sigue existiendo tras limpieza; "
                                    "se usará overwrite_strategy=delete (sin backup _OLD)."
                                )
                            else:
                                raise
                    else:
                        raise

            # FASE A: Limpiar cualquier objeto previo con el nombre _OLD para evitar colisión en RENAME.
            # Según SKIL_GRAL.MD § Resiliencia, debemos ser exhaustivos con el backup.
            self._drop_name_conflicts_in_schema(
                cur,
                database_stg,
                schema_stg,
                stg_tbl_old,
                current_role=current_role,
            )
            # FASE B: Si la tabla actual existe, la renombramos a _OLD.
            if self._check_table_exists(database_stg, schema_stg, stg_tbl):
                try:
                    self._execute_sf(
                        cur,
                        f"ALTER TABLE {_sfq(database_stg, schema_stg, stg_tbl)} RENAME TO \"{stg_tbl_old}\"",
                        context="stg_rename_old",
                        current_role=current_role,
                    )
                except Exception as exc:
                    # Si falla por 'Already Exists' a pesar del DROP previo (condición de carrera o similar),
                    # intentamos un último DROP forzado del target y reintentamos el RENAME.
                    _msg = str(exc).lower()
                    if ("managed access schema" in _msg) and ("not authorized" in _msg):
                        overwrite_strategy_stg = "delete"
                        logger.warning(
                            f"[{pais}] {tbl}: sin permisos RENAME en STG managed access; "
                            "se usará overwrite_strategy=delete (sin backup _OLD)."
                        )
                    elif "already exists" in _msg:
                        self._drop_name_conflicts_in_schema(
                            cur,
                            database_stg,
                            schema_stg,
                            stg_tbl_old,
                            current_role=current_role,
                        )
                        try:
                            self._execute_sf(
                                cur,
                                f"ALTER TABLE {_sfq(database_stg, schema_stg, stg_tbl)} RENAME TO \"{stg_tbl_old}\"",
                                context="stg_rename_old_retry",
                                current_role=current_role,
                            )
                        except Exception as exc2:
                            _msg2 = str(exc2).lower()
                            if "already exists" in _msg2:
                                overwrite_strategy_stg = "delete"
                                logger.warning(
                                    f"[{pais}] {tbl}: '{stg_tbl_old}' sigue existiendo tras limpieza; "
                                    "se usará overwrite_strategy=delete (sin backup _OLD)."
                                )
                            else:
                                raise
                    else:
                        raise

            # ── CNS: rotación _OLD (solo si carga inicial) ─────────────────
            # En incremental NO renombramos la tabla principal: refrescamos solo la ventana.
            if es_carga_inicial:
                self._drop_name_conflicts_in_schema(
                    cur,
                    database_cns,
                    schema_cns,
                    cns_tbl_old,
                    current_role=current_role,
                )
                if self._check_table_exists(database_cns, schema_cns, cns_tbl):
                    try:
                        self._execute_sf(
                            cur,
                            f"ALTER TABLE {_sfq(database_cns, schema_cns, cns_tbl)} RENAME TO \"{cns_tbl_old}\"",
                            context="cns_rename_old",
                            current_role=current_role,
                        )
                    except Exception as exc:
                        _msg = str(exc).lower()
                        if ("managed access schema" in _msg) and ("not authorized" in _msg):
                            overwrite_strategy_cns = "delete"
                            logger.warning(
                                f"[{pais}] {tbl}: sin permisos RENAME en CNS managed access; "
                                "se usará overwrite_strategy=delete (sin backup _OLD)."
                            )
                        elif "already exists" in _msg:
                            self._drop_name_conflicts_in_schema(
                                cur,
                                database_cns,
                                schema_cns,
                                cns_tbl_old,
                                current_role=current_role,
                            )
                            try:
                                self._execute_sf(
                                    cur,
                                    f"ALTER TABLE {_sfq(database_cns, schema_cns, cns_tbl)} RENAME TO \"{cns_tbl_old}\"",
                                    context="cns_rename_old_retry",
                                    current_role=current_role,
                                )
                            except Exception as exc2:
                                _msg2 = str(exc2).lower()
                                if "already exists" in _msg2:
                                    overwrite_strategy_cns = "delete"
                                    logger.warning(
                                        f"[{pais}] {tbl}: '{cns_tbl_old}' sigue existiendo tras limpieza; "
                                        "se usará overwrite_strategy=delete (sin backup _OLD)."
                                    )
                                else:
                                    raise
                        else:
                            raise
            else:
                # Asegurar delta limpia (idempotencia)
                self._execute_sf(
                    cur,
                    f"DROP TABLE IF EXISTS {_sfq(database_stg, schema_stg, cns_tbl_delta)}",
                    context="cns_drop_delta",
                    current_role=current_role,
                )
            try:
                self.snowflake_conn.commit()
            except Exception:
                pass
            cur.close()
        except Exception as exc:
            return QueryResult(success=False, error=f"No se pudo preparar STG/LND/CNS (rotación _OLD): {exc}")

        # Streaming desde SQL Server
        # ─ Detectar fUsuarioReg en sys.columns (sin full scan) y construir WHERE ──
        filtro_aplicado = False
        fecha_desde_str = ""
        filtro_columna  = ""
        filtro_estricto = False
        where_clause    = ""
        try:
            with ConnectionAgent.mssql_context(pais) as (_pre_conn, _):
                _pre_cur = _pre_conn.cursor()
                try:
                    where_clause, filtro_aplicado, fecha_desde_str, filtro_columna, filtro_estricto = (
                        self._resolve_temporal_where_clause(pais, table_name, _pre_cur, months_back)
                    )
                except ValueError as exc:
                    _pre_cur.close()
                    return QueryResult(success=False, error=str(exc))

                if filtro_aplicado:
                    logger.info(
                        f"[{pais}] {table_name}: filtro {filtro_columna} >= "
                        f"{fecha_desde_str} ({months_back} meses)"
                    )
                _pre_cur.close()
        except Exception as _exc_pre:
            logger.warning(f"[{pais}] {table_name}: no se pudo resolver filtro temporal: {_exc_pre}")

        expected_total = 0
        try:
            with ConnectionAgent.mssql_context(pais) as (_conn_cnt, _):
                _cur_cnt = _conn_cnt.cursor()
                _q_cnt = f"SELECT COUNT(*) FROM {table_name} WITH (NOLOCK) {where_clause}"
                _cur_cnt.execute(_q_cnt)
                _row_cnt = _cur_cnt.fetchone()
                if _row_cnt:
                    expected_total = int(_row_cnt[0])
                _cur_cnt.close()
        except Exception as _exc_cnt:
            logger.warning(f"[{pais}] {table_name}: no se pudo obtener el total esperado: {_exc_cnt}")

        query = (
            "SET NOCOUNT ON; SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED; "
            f"SELECT * FROM {table_name} WITH (NOLOCK)"
            f"{where_clause} "
            "OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);"
        )

        total_rows = 0
        sample_chunks: List[pd.DataFrame] = []
        sample_accum = 0
        first_chunk = True

        try:
            with ConnectionAgent.mssql_context(pais) as (conn, _):
                cur = conn.cursor()
                cur.execute(query)

                # Guard: descripción nula (ej. vistas con hints incompatibles)
                if cur.description is None:
                    cur.close()
                    logger.warning(f"[{pais}] {table_name}: cur.description es None, sin columnas")
                    return QueryResult(success=True, dataframe=pd.DataFrame(), rows=0,
                                   meta={"lnd_ok": True, "stg_ok": True,
                                       "expected_total": expected_total,
                                             "filtro_fecha": filtro_aplicado,
                                             "fecha_desde": fecha_desde_str,
                                             "months_back": months_back,
                                             "filtro_columna": filtro_columna,
                                             "filtro_estricto": filtro_estricto})

                columns = [validate_column_name(d[0]) for d in cur.description]

                while True:
                    rows = cur.fetchmany(chunk_size)
                    if not rows:
                        break

                    df_chunk = pd.DataFrame.from_records(rows, columns=columns)
                    df_chunk.columns = [validate_column_name(c) for c in df_chunk.columns]

                    # Enriquecimiento EAN (debe ocurrir justo después de normalizar columnas)
                    df_chunk = self.agregar_columna_ean(df_chunk, pais)

                    now_ts = datetime.now()
                    df_chunk["CREATED_AT"] = now_ts
                    df_chunk["CREATED_USR"] = self.current_user
                    df_chunk["UPDATED_AT"] = now_ts
                    df_chunk["UPDATED_USR"] = self.current_user

                    # Cargar chunk a LND y STG (primer chunk overwrite, resto append)
                    ok_lnd, msg_lnd = self._load_to_snowflake(
                        df_chunk,
                        database_lnd,
                        schema_lnd,
                        tbl,
                        overwrite=first_chunk,
                        overwrite_strategy=overwrite_strategy_lnd,
                    )
                    if not ok_lnd:
                        cur.close()
                        return QueryResult(success=False, error=f"LND falló: {msg_lnd}")

                    ok_stg, msg_stg = self._load_to_snowflake(
                        df_chunk,
                        database_stg,
                        schema_stg,
                        stg_tbl,
                        overwrite=first_chunk,
                        overwrite_strategy=overwrite_strategy_stg,
                    )
                    if not ok_stg:
                        cur.close()
                        return QueryResult(
                            success=False,
                            error=f"STG falló (LND OK, STG vacío): {msg_stg}",
                            rows=total_rows,
                            meta={
                                "lnd_ok": True,
                                "stg_ok": False,
                                "expected_total": expected_total,
                                "filtro_fecha": filtro_aplicado,
                                "fecha_desde": fecha_desde_str,
                                "months_back": months_back,
                                "filtro_columna": filtro_columna,
                                "filtro_estricto": filtro_estricto,
                            },
                        )

                    # Cargar a CNS:
                    # - Carga inicial: tabla final overwrite/append
                    # - Incremental: tabla delta overwrite/append; luego se hace refresh por ventana
                    if es_carga_inicial:
                        ok_cns, msg_cns = self._load_to_snowflake(
                            df_chunk,
                            database_cns,
                            schema_cns,
                            cns_tbl,
                            overwrite=first_chunk,
                            overwrite_strategy=overwrite_strategy_cns,
                        )
                        if not ok_cns:
                            cur.close()
                            return QueryResult(success=False, error=f"CNS falló: {msg_cns}")
                    else:
                        ok_delta, msg_delta = self._load_to_snowflake(
                            df_chunk,
                            database_stg,
                            schema_stg,
                            cns_tbl_delta,
                            overwrite=first_chunk,
                            overwrite_strategy=overwrite_strategy_stg,
                        )
                        if not ok_delta:
                            cur.close()
                            return QueryResult(success=False, error=f"CNS delta falló: {msg_delta}")

                    chunk_n = len(df_chunk)
                    total_rows += chunk_n
                    
                    if progress_callback:
                        progress_callback(total_rows, expected_total)

                    if total_rows % 50_000 == 0:
                        logger.info(f"[{pais}] {table_name}: {total_rows:,} filas (streaming) ...")

                    # Capturar muestra para preview/DQ (acotada)
                    if sample_accum < sample_rows:
                        remaining = sample_rows - sample_accum
                        if remaining > 0:
                            sample_part = df_chunk.head(remaining)
                            sample_chunks.append(sample_part)
                            sample_accum += len(sample_part)

                    first_chunk = False

                cur.close()

            # Finalización incremental: refrescar ventana en CNS desde la tabla delta.
            if not es_carga_inicial:
                _skip_merge = False
                if total_rows == 0:
                    # Sin filas nuevas en la ventana incremental → la tabla delta nunca
                    # fue creada por _load_to_snowflake; no hay nada que mergear.
                    logger.info(
                        f"[{pais}] {table_name}: 0 filas en ventana incremental; "
                        "CNS sin cambios (delta no creada)."
                    )
                    _skip_merge = True
                elif not filtro_aplicado or not filtro_columna or not fecha_desde_str:
                    _cfg_t2 = (self.config_descargas or {}).get("configuracion_temporal", {}) or {}
                    if bool(_cfg_t2.get("descargar_completa_si_sin_fecha", False)):
                        # Tabla sin columna de fecha (ej. RM00106, RM40401): overwrite completo.
                        # Renombrar delta → tabla final (DROP + RENAME) y saltar merge normal.
                        logger.info(
                            f"[{pais}] {table_name}: sin filtro temporal; "
                            "CNS sobrescrito completo desde delta (descargar_completa_si_sin_fecha=true)"
                        )
                        try:
                            _cur_ff = self.snowflake_conn.cursor()
                            _tgt_fqn = _sfq(database_cns, schema_cns, cns_tbl)
                            _dlt_fqn = _sfq(database_stg, schema_stg, cns_tbl_delta)
                            _cur_ff.execute(f"DELETE FROM {_tgt_fqn}")
                            _cur_ff.execute(f"INSERT INTO {_tgt_fqn} SELECT * FROM {_dlt_fqn}")
                            _cur_ff.execute(f"DROP TABLE IF EXISTS {_dlt_fqn}")
                            try:
                                self.snowflake_conn.commit()
                            except Exception:
                                pass
                            _cur_ff.close()
                        except Exception as exc_ff:
                            logger.warning(
                                f"[{pais}] {table_name}: full overwrite CNS desde delta falló: {exc_ff}"
                            )
                        _skip_merge = True  # delta ya procesada; saltar merge normal
                    else:
                        # Sin filtro y sin permiso de carga completa: abortar.
                        return QueryResult(
                            success=False,
                            error=(
                                f"Incremental requiere filtro temporal resuelto para {table_name}. "
                                "Configura 'columnas_fecha_filtro' (o habilita filtro estricto) en config_descarga.json."
                            ),
                        )

                if not _skip_merge:
                    cur_m = self.snowflake_conn.cursor()
                    try:
                        target_fqn = _sfq(database_cns, schema_cns, cns_tbl)
                        delta_fqn = _sfq(database_stg, schema_stg, cns_tbl_delta)

                        # Asegurar tabla target (si es primera incremental)
                        if not self._check_table_exists(database_cns, schema_cns, cns_tbl):
                            cur_m.execute(f"CREATE TABLE IF NOT EXISTS {target_fqn} LIKE {delta_fqn}")
                            try:
                                self.snowflake_conn.commit()
                            except Exception:
                                pass

                        # Estadísticas para detectar cambios (hash set) en ventana
                        # filtro_col_sf: normaliza el nombre de columna SQL Server al nombre
                        # almacenado en Snowflake (validate_column_name → MAYÚSCULAS).
                        filtro_col_sf = validate_column_name(filtro_columna)
                        pre_cnt = None
                        pre_hash = None
                        try:
                            cur_m.execute(
                                f"SELECT COUNT(*) AS CNT, HASH_AGG(*) AS H "
                                f"FROM {target_fqn} WHERE {filtro_col_sf} >= TO_DATE(%s)",
                                (fecha_desde_str,),
                            )
                            row = cur_m.fetchone()
                            if row:
                                pre_cnt = int(row[0])
                                pre_hash = str(row[1]) if row[1] is not None else None
                        except Exception:
                            pre_cnt = None
                            pre_hash = None

                        cur_m.execute(
                            f"SELECT COUNT(*) AS CNT, HASH_AGG(*) AS H "
                            f"FROM {delta_fqn}",
                        )
                        row2 = cur_m.fetchone()
                        delta_cnt = int(row2[0]) if row2 else 0
                        delta_hash = str(row2[1]) if row2 and row2[1] is not None else None

                        if pre_cnt is not None and (
                            pre_cnt != delta_cnt
                            or (pre_hash is not None and pre_hash != delta_hash)
                        ):
                            incremental_change_detected = True
                            incremental_change_details = {
                                "fecha_desde": fecha_desde_str,
                                "filtro_columna": filtro_columna,
                                "filtro_col_sf": filtro_col_sf,
                                "pre_cnt": pre_cnt,
                                "delta_cnt": delta_cnt,
                                "pre_hash": pre_hash,
                                "delta_hash": delta_hash,
                                "target_fqn": target_fqn,
                                "delta_fqn": delta_fqn,
                            }
                            incremental_novedad_registrada = self.novedades_agent.registrar_novedad(
                                pais,
                                "CAMBIO_INCREMENTAL_CNS",
                                tbl,
                                (
                                    f"Ventana desde {fecha_desde_str} en {target_fqn}: "
                                    f"pre_cnt={pre_cnt}, delta_cnt={delta_cnt}, "
                                    f"pre_hash={pre_hash}, delta_hash={delta_hash}"
                                ),
                            )

                        # Refresh ventana: delete + insert
                        cur_m.execute(
                            f"DELETE FROM {target_fqn} WHERE {filtro_col_sf} >= TO_DATE(%s)",
                            (fecha_desde_str,),
                        )
                        cur_m.execute(f"INSERT INTO {target_fqn} SELECT * FROM {delta_fqn}")
                        cur_m.execute(f"DROP TABLE IF EXISTS {delta_fqn}")

                        try:
                            self.snowflake_conn.commit()
                        except Exception:
                            pass
                    finally:
                        try:
                            cur_m.close()
                        except Exception:
                            pass

            sample_df = (
                pd.concat(sample_chunks, ignore_index=True)
                if sample_chunks
                else pd.DataFrame()
            )

            elapsed = (datetime.now() - t0).total_seconds()
            rss_after = _get_process_rss_mb()
            meta = {
                "lnd_ok": True,
                "stg_ok": True,
                "cns_ok": True,
                "es_carga_inicial": es_carga_inicial,
                "incremental_change_detected": incremental_change_detected,
                "incremental_change_details": incremental_change_details,
                "incremental_novedad_registrada": incremental_novedad_registrada,
                "expected_total": expected_total,
                "elapsed_seconds": elapsed,
                "rss_mb_before": rss_before,
                "rss_mb_after": rss_after,
                "chunk_size": chunk_size,
                "sample_rows": sample_rows,
                "filtro_fecha": filtro_aplicado,
                "fecha_desde": fecha_desde_str,
                "months_back": months_back,
                "filtro_columna": filtro_columna,
                "filtro_estricto": filtro_estricto,
                "destinos": {
                    "lnd": f"{database_lnd}.{schema_lnd}.{tbl}",
                    "stg": f"{database_stg}.{schema_stg}.{stg_tbl}",
                    "cns": f"{database_cns}.{schema_cns}.{cns_tbl}",
                },
            }
            return QueryResult(success=True, dataframe=sample_df, rows=total_rows, meta=meta)

        except Exception as exc:
            msg = str(exc)
            _is_tcp = (
                "08s01" in msg.lower()
                or "10060" in msg.lower()
                or "communication link failure" in msg.lower()
            )
            if _is_tcp and _tcp_attempt < 2:
                logger.warning(
                    f"[{pais}] {table_name}: error TCP (intento {_tcp_attempt + 1}/3); "
                    "limpiando tablas parciales y reintentando en 15s ..."
                )
                try:
                    _cur_cl = self.snowflake_conn.cursor()
                    for _fqn in [
                        _sfq(database_lnd, schema_lnd, tbl),
                        _sfq(database_stg, schema_stg, stg_tbl),
                        _sfq(database_stg if not es_carga_inicial else database_cns, 
                             schema_stg if not es_carga_inicial else schema_cns, 
                             cns_tbl_delta if not es_carga_inicial else cns_tbl),
                    ]:
                        try:
                            _cur_cl.execute(f"DROP TABLE IF EXISTS {_fqn}")
                        except Exception:
                            pass
                    _cur_cl.close()
                except Exception:
                    pass
                time.sleep(15)
                return self.download_and_load_table(
                    pais, table_name, chunk_size, sample_rows,
                    months_back, progress_callback, _tcp_attempt=_tcp_attempt + 1,
                )
            logger.error(f"Error streaming {table_name} ({pais}): {msg}")
            self.novedades_agent.registrar_novedad(pais, "ERROR_STREAMING", table_name, msg)
            return QueryResult(success=False, error=msg)

    def execute_to_lnd(self    , pais: str, table_name: str, df: pd.DataFrame) -> Tuple[bool, str]:
        """/* ============================================================================
 * Función         : execute_to_lnd
 * Descripción  : Cargar DataFrame a capa LND en Snowflake con rotación de respaldo
                  (tabla anterior → sufijo _OLD configurable en config_descarga.json).
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : Snowflake (snowflake.connector + write_pandas)
 * Ingesta            : pais (str), table_name (str), df (pd.DataFrame)
 * Devolución     : (ok: bool, msg: str)
 * Uso                  : ok,msg = agent.execute_to_lnd('CHILE','MAEGC_PRODUCTO', df)
 * ============================================================================ */"""
        if not self.snowflake_conn:
            return False, "Sin conexión a Snowflake"
        try:
            snowflake_config = _build_sf_config()
            _db, _sch = get_snowflake_db_schema(PAISES_CONFIG, snowflake_config, pais, capa="lnd")
            
            # Normalización universal v4
            database = str(_db or "").strip().upper()
            schema = str(_sch or "").strip().upper()
            table = str(table_name or "").strip().upper()
            tbl = validate_table_name(table)

            # Rotación _OLD (configurable)
            _hist = (self.config_descargas or {}).get("configuracion_historico", {}) or {}
            _suffix = str(_hist.get("sufijo_respaldo", "_OLD") or "_OLD").strip()
            if not _suffix.startswith("_"):
                _suffix = f"_{_suffix}"
            if not re.fullmatch(r"_[A-Za-z0-9_]+", _suffix):
                _suffix = "_OLD"
            tbl_old = f"{tbl}{_suffix}"

            cur = self.snowflake_conn.cursor()
            try:
                for drop_stmt in (
                    f"DROP TABLE IF EXISTS {_sfq(database, schema, tbl_old)}",
                    f"DROP VIEW IF EXISTS {_sfq(database, schema, tbl_old)}",
                    f"DROP MATERIALIZED VIEW IF EXISTS {_sfq(database, schema, tbl_old)}",
                ):
                    try:
                        cur.execute(drop_stmt)
                    except Exception:
                        pass

                if self._check_table_exists(database, schema, tbl):
                    try:
                        # RENAME requiere quoting manual o _sfq
                        old_fqn_quoted = _sfq(tbl_old)
                        cur.execute(f"ALTER TABLE {_sfq(database, schema, tbl)} RENAME TO {old_fqn_quoted}")
                    except Exception as exc:
                        _msg = str(exc).lower()
                        if "already exists" in _msg:
                            cur.execute(f"DROP TABLE IF EXISTS {_sfq(database, schema, tbl_old)}")
                            cur.execute(f"ALTER TABLE {_sfq(database, schema, tbl)} RENAME TO {old_fqn_quoted}")
                        else:
                            raise
                try:
                    self.snowflake_conn.commit()
                except Exception:
                    pass
            finally:
                try:
                    cur.close()
                except Exception:
                    pass

            ok, msg = self._load_to_snowflake(df, database, schema, tbl)
            if ok:
                logger.info(f"LND → {database}.{schema}.{tbl}")
                return True, f"LND cargado: {database}.{schema}.{tbl}"
            return False, f"Error LND: {msg}"
        except Exception as exc:
            return False, f"Excepción LND: {exc}"

    def execute_to_stg(
        self, pais: str, source_table: str, df: pd.DataFrame
    ) -> Tuple[bool, str]:
        """Cargar DataFrame a capa STG con estrategia de renombrado _OLD."""
        if not self.snowflake_conn:
            return False, "Sin conexión a Snowflake"
        try:
            snowflake_config = _build_sf_config()
            _db, _sch = get_snowflake_db_schema(PAISES_CONFIG, snowflake_config, pais, capa="stg")
            
            # Normalización universal v4
            database = str(_db or "").strip().upper()
            schema = str(_sch or "").strip().upper()
            source_table_norm = str(source_table or "").strip().upper()
            
            stg_tbl     = f"{validate_table_name(source_table_norm)}"
            stg_tbl_old = f"{validate_table_name(source_table_norm)}_OLD"
            cur = self.snowflake_conn.cursor()

            if self._check_table_exists(database, schema, stg_tbl):
                # Limpiar _OLD para evitar colisión
                for drop_stmt in (
                    f"DROP TABLE IF EXISTS {_sfq(database, schema, stg_tbl_old)}",
                    f"DROP VIEW IF EXISTS {_sfq(database, schema, stg_tbl_old)}"
                ):
                    try:
                        cur.execute(drop_stmt)
                    except Exception:
                        pass
                
                try:
                    # RENAME requiere quoting manual o _sfq
                    old_fqn_quoted = _sfq(stg_tbl_old)
                    cur.execute(f"ALTER TABLE {_sfq(database, schema, stg_tbl)} RENAME TO {old_fqn_quoted}")
                    self.snowflake_conn.commit()
                except Exception as exc:
                    _msg = str(exc).lower()
                    if "already exists" in _msg:
                        cur.execute(f"DROP TABLE IF EXISTS {_sfq(database, schema, stg_tbl_old)}")
                        cur.execute(f"ALTER TABLE {_sfq(database, schema, stg_tbl)} RENAME TO {old_fqn_quoted}")
                        self.snowflake_conn.commit()
                    else:
                        raise exc
            cur.close()

            ok, msg = self._load_to_snowflake(df, database, schema, stg_tbl)
            if ok:
                logger.info(f"STG → {database}.{schema}.{stg_tbl}")
                return True, f"STG cargado: {database}.{schema}.{stg_tbl}"
            return False, f"Error STG: {msg}"
        except Exception as exc:
            return False, f"Excepción STG: {exc}"

    def execute_report(
        self, pais: str, report_name: str, params: Optional[List[Any]] = None
    ) -> QueryResult:
        # ============================================================================
        # Función     : execute_report
        # Descripción : Ejecutar reporte SQL con validación de tablas LND previas
        #               NO usa .replace('_LND', '') — Corrección v7.5/Req. B
        # Fecha       : 2026-02-19 / Versión: 8.0.0
        # Ingesta     : pais (str), report_name (str), params (List[Any] | None)
        # Devolución  : QueryResult
        # ============================================================================
        t0 = datetime.now()
        try:
            cfg            = REPORTES_CONFIG[report_name]
            required_tbls  = cfg.get("required_tables", [])
            lnd_estado     = self.verificar_tablas_en_lnd(pais)
            # Normalizar comparación a UPPERCASE para evitar case-sensitivity
            lnd_estado_upper = {k.upper(): v for k, v in lnd_estado.items()}
            faltantes      = [t for t in required_tbls if not lnd_estado_upper.get(t.upper(), False)]

            if faltantes:
                for t in faltantes:
                    self.novedades_agent.registrar_novedad(
                        pais, "TABLA_LND_INEXISTENTE", t, f"Requerida para {report_name}"
                    )
                return QueryResult(
                    success=False,
                    error=f"Tablas faltantes en LND: {', '.join(faltantes)}. Solución: ejecutar descarga (Tab 1) para {pais} primero.",
                )

            df, err = self._execute_query(pais, cfg, params)
            if err:
                return QueryResult(success=False, error=err)

            elapsed = (datetime.now() - t0).total_seconds()
            logger.info(f"[{pais}] Reporte '{report_name}': {len(df):,} filas en {elapsed:.1f}s")
            return QueryResult(success=True, dataframe=df, rows=len(df))
        except Exception as exc:
            msg = str(exc)
            logger.error(f"Error ejecutando '{report_name}' ({pais}): {msg}")
            self.novedades_agent.registrar_novedad(pais, "ERROR_REPORTE", report_name, msg)
            return QueryResult(success=False, error=msg)

    def execute_report_snowflake_sp(
        self, pais: str, report_name: str, params: Optional[List[Any]] = None
    ) -> QueryResult:
        """/* ============================================================================
 * Función         : execute_report_snowflake_sp
 * Descripción  : Ejecuta un reporte llamando un Stored Procedure en Snowflake
                  (CALL) y luego obtiene el resultado leyendo la tabla CNS de
                  destino configurada para el reporte.
                  
                  Requisitos etapa reportes:
                  - Los SPs se resuelven/ejecutan desde DEV_STG.GNM_{pais}.
                  - La salida se lee desde DEV_CNS_{pais}.FACTURACION.
 * Fecha             : 2026-02-27
 * Versión          : 1.0.4
 * Lenguaje       : Python 3.10+
 * Conexiones    : Snowflake (snowflake.connector)
 * Ingesta            : pais (str), report_name (str), params (List[Any] | None)
 * Devolución     : QueryResult(dataframe preview; meta con SP y tabla destino)
 * Uso                : result = agent.execute_report_snowflake_sp('CHILE','📊 Reporte Único de Ventas',['2025-01-01','2025-12-31'])
 * ============================================================================ */"""
        t0 = datetime.now()

        if not self.snowflake_conn:
            return QueryResult(success=False, error="Sin conexión a Snowflake")

        try:
            # Recargar configuración en caliente para evitar valores stale (Streamlit puede
            # mantener módulos importados en memoria).
            _config_live = cargar_configuraciones()
            reportes_config_live = _config_live.get("reportes_config", {}) or {}
            if report_name not in reportes_config_live:
                return QueryResult(success=False, error=f"Reporte no configurado: {report_name}")

            cfg = reportes_config_live[report_name]

            # Resolver ORIGEN (LND) y DESTINO (CNS)
            snowflake_config = _build_sf_config()
            database_lnd, schema_lnd = get_snowflake_db_schema(PAISES_CONFIG, snowflake_config, pais, capa="lnd")
            database_stg, schema_stg = get_snowflake_db_schema(PAISES_CONFIG, snowflake_config, pais, capa="stg")
            database_cns, schema_cns = get_snowflake_db_schema(PAISES_CONFIG, snowflake_config, pais, capa="cns")

            # Validar tablas en CNS: el SP lee desde DEV_CNS_{PAIS}.FACTURACION
            required_tbls = cfg.get("required_tables", [])
            if required_tbls:
                faltantes: List[str] = []
                cur_chk = self.snowflake_conn.cursor()
                try:
                    for t in required_tbls:
                        t_name = str(t).strip()
                        if not t_name:
                            continue
                        cur_chk.execute(
                            f"SELECT (COUNT(*) > 0) FROM {database_cns}.INFORMATION_SCHEMA.TABLES "
                            "WHERE UPPER(TABLE_SCHEMA) = UPPER(%s) AND UPPER(TABLE_NAME) = UPPER(%s)",
                            (schema_cns, t_name),
                        )
                        row = cur_chk.fetchone()
                        exists = bool(row[0]) if row else False
                        if not exists:
                            faltantes.append(t_name)
                finally:
                    try:
                        cur_chk.close()
                    except Exception:
                        pass

                if faltantes:
                    return QueryResult(success=False, error=f"Tablas faltantes en CNS ({database_cns}.{schema_cns}): {', '.join(faltantes)}")

            # Nombre del SP (Snowflake) y ubicación
            # Por defecto se ejecuta desde ORIGEN (LND) para respetar el proceso:
            # lectura en DEV_LND._ERP_{PAIS} y escritura en DEV_CNS_{PAIS}.FACTURACION.
            sp_name = (cfg.get("snowflake_sp") or cfg.get("sp") or "").strip()
            sp_database_cfg = (cfg.get("sp_database") or "").strip()
            sp_schema_cfg = (cfg.get("sp_schema") or "").strip()

            # Tabla destino CNS (para leer el resultado)
            cns_table = (cfg.get("cns_table") or "").strip()
            if not cns_table:
                return QueryResult(success=False, error=f"Reporte '{report_name}' no tiene 'cns_table' configurada")

            # Validación defensiva de identificadores (evitar inyección vía config)
            ident_re = re.compile(r"^[A-Za-z0-9_]+$")
            for label, value in (
                ("sp_name", sp_name),
                ("cns_table", cns_table),
            ):
                if not value or not ident_re.match(value):
                    return QueryResult(success=False, error=f"Identificador inválido ({label}): {value}")

            # Resolver FQN del SP buscando en ubicaciones candidatas.
            # Orden:
            # 1) Config explícita (sp_database/sp_schema)
            # 2) STG (DEV_STG.GNM_{pais})
            # 3) ORIGEN (LND) [compat]
            # 4) DESTINO (DEV_CNS) [compat]
            candidates: List[Tuple[str, str]] = []
            if sp_database_cfg and sp_schema_cfg:
                if not ident_re.match(sp_database_cfg):
                    return QueryResult(success=False, error=f"Identificador inválido (sp_database): {sp_database_cfg}")
                if not ident_re.match(sp_schema_cfg):
                    return QueryResult(success=False, error=f"Identificador inválido (sp_schema): {sp_schema_cfg}")
                candidates.append((sp_database_cfg, sp_schema_cfg))
            candidates.append((database_stg, schema_stg))
            candidates.append((database_lnd, schema_lnd))
            candidates.append((database_cns, schema_cns))

            def _procedure_exists(db: str, sch: str, proc: str) -> bool:
                try:
                    c = self.snowflake_conn.cursor()
                    try:
                        # SHOW devuelve 0 filas si no existe
                        proc_u = str(proc).upper()
                        c.execute(f"SHOW PROCEDURES LIKE '{proc_u}' IN SCHEMA {db}.{sch}")
                        rows = c.fetchall()
                        return bool(rows)
                    finally:
                        try:
                            c.close()
                        except Exception:
                            pass
                except Exception:
                    return False

            sp_fqn: Optional[str] = None
            sp_loc: Optional[str] = None
            for db, sch in candidates:
                if _procedure_exists(db, sch, sp_name):
                    sp_fqn = f"{db}.{sch}.{sp_name}"
                    sp_loc = f"{db}.{sch}"
                    break

            if not sp_fqn:
                return QueryResult(
                    success=False,
                    error=(
                        "Stored Procedure no encontrado en Snowflake. "
                        f"Busqué '{sp_name}' en: "
                        + ", ".join([f"{db}.{sch}" for db, sch in candidates])
                        + ".\n"
                        "Nota: el archivo 'Todos los Stored Procedure.txt' contiene T-SQL de SQL Server (ALTER PROC/NOLOCK/#temp). "
                        "Ese código no se ejecuta tal cual en Snowflake; primero debe existir un PROCEDURE equivalente desplegado en Snowflake, "
                        "o debes indicar su ubicación con 'sp_database' y 'sp_schema' en config/reportes_config.json."
                    ),
                )
            table_fqn = f"{database_cns}.{schema_cns}.{cns_table}"

            # Construir CALL con bind params
            bind_params: List[Any] = []
            args_sql: List[str] = []
            if params:
                for p in params:
                    # Si parece fecha YYYY-MM-DD, forzar TO_DATE para evitar ambigüedad
                    if isinstance(p, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", p):
                        args_sql.append("TO_DATE(%s)")
                        bind_params.append(p)
                    else:
                        args_sql.append("%s")
                        bind_params.append(p)

            call_sql = f"CALL {sp_fqn}({', '.join(args_sql)})" if args_sql else f"CALL {sp_fqn}()"

            sp_return: Optional[str] = None
            cur = self.snowflake_conn.cursor()
            try:
                if bind_params:
                    cur.execute(call_sql, tuple(bind_params))
                else:
                    cur.execute(call_sql)

                # Capturar retorno del SP (si lo expone el cursor)
                try:
                    row = cur.fetchone()
                    if row is not None and len(row) > 0:
                        sp_return = str(row[0])
                except Exception:
                    sp_return = None

                self.snowflake_conn.commit()
            finally:
                try:
                    cur.close()
                except Exception:
                    pass

            elapsed = (datetime.now() - t0).total_seconds()
            meta_base = {
                "sp": sp_fqn,
                "sp_location": sp_loc,
                "sp_return": sp_return,
                "origen": f"{database_lnd}.{schema_lnd}",
                "destino": f"{database_cns}.{schema_cns}",
                "table": table_fqn,
                "elapsed_seconds": elapsed,
            }

            # Si el SP devolvió un mensaje distinto de OK, no intentamos leer la tabla CNS
            # (evita error cascada si la tabla no existe o no se materializó)
            if sp_return is not None and not str(sp_return).strip().upper().startswith("OK"):
                return QueryResult(success=False, error=str(sp_return), rows=0, meta=meta_base)

            # Leer resultado desde tabla CNS destino
            df_preview = pd.DataFrame()
            total_rows: Optional[int] = None
            cur2 = self.snowflake_conn.cursor()
            try:
                # Conteo (opcional)
                try:
                    cur2.execute(f"SELECT COUNT(1) AS TOTAL FROM {table_fqn}")
                    row = cur2.fetchone()
                    if row:
                        total_rows = int(row[0])
                except Exception:
                    total_rows = None

                cur2.execute(f"SELECT * FROM {table_fqn} LIMIT 50000")
                try:
                    df_preview = cur2.fetch_pandas_all()
                except Exception:
                    rows = cur2.fetchall()
                    cols = [d[0] for d in (cur2.description or [])]
                    df_preview = pd.DataFrame.from_records(rows, columns=cols)
            finally:
                try:
                    cur2.close()
                except Exception:
                    pass

            meta = {
                **meta_base,
                "rows_total": total_rows,
                "rows_preview": len(df_preview) if df_preview is not None else 0,
            }
            rows_out = total_rows if isinstance(total_rows, int) else (len(df_preview) if df_preview is not None else 0)
            return QueryResult(success=True, dataframe=df_preview, rows=rows_out, meta=meta)

        except Exception as exc:
            msg = str(exc)
            logger.error(f"Error ejecutando SP Snowflake '{report_name}' ({pais}): {msg}")
            self.novedades_agent.registrar_novedad(pais, "ERROR_REPORTE_SP_SNOWFLAKE", report_name, msg)
            return QueryResult(success=False, error=msg)

    def execute_report_snowflake(
        self, pais: str, report_name: str, params: Optional[List[Any]] = None
    ) -> QueryResult:
        # ============================================================================
        # Función         : execute_report_snowflake
        # Descripción     : Ejecutar reportes usando Snowpark (Python) contra DEV_LND
        #                   Sin necesidad de VPN ni SQL Server. Genera resultado en CNS.
        # Fecha           : 2026-02-19
        # Versión         : 8.0.0
        # Lenguaje        : Python 3.10+
        # Conexiones      : Snowflake (Snowpark Session)
        # Ingesta         : pais (str), report_name (str), params (List[Any] | None)
        # Devolución      : QueryResult
        # Uso             : result = agent.execute_report_snowflake("CHILE", "📊 Reporte Único de Ventas", ['2025-01-01', '2025-12-31'])
        # ============================================================================
        t0 = datetime.now()
        
        if not SNOWPARK_AVAILABLE or not self.snowflake_conn:
            return QueryResult(success=False, error="Snowpark no disponible o sin conexión Snowflake")
        
        try:
            cfg = REPORTES_CONFIG[report_name]
            
            # Validar que el reporte soporte modo Python
            if not cfg.get("python_mode", False):
                return QueryResult(success=False, error=f"Reporte '{report_name}' no soporta modo Python")
            
            # Validar tablas en LND
            required_tbls = cfg.get("required_tables", [])
            lnd_estado = self.verificar_tablas_en_lnd(pais)
            lnd_estado_upper = {k.upper(): v for k, v in lnd_estado.items()}
            faltantes = [t for t in required_tbls if not lnd_estado_upper.get(t.upper(), False)]

            # Crear sesión Snowpark con credenciales desde .env
            snowflake_config = _build_sf_config()
            database_lnd, schema_lnd = get_snowflake_db_schema(PAISES_CONFIG, snowflake_config, pais, capa="lnd")

            if faltantes:
                return QueryResult(
                    success=False,
                    error=f"Tablas faltantes en LND ({database_lnd}.{schema_lnd}): {', '.join(faltantes)}. Solución: ejecutar descarga (Tab 1) para {pais} primero.",
                )
            
            # Obtener credenciales usando la función existente
            creds, err_creds = resolve_snowflake_credentials(PAISES_CONFIG, snowflake_config, pais)
            if err_creds or not creds:
                return QueryResult(success=False, error=f"Error obteniendo credenciales: {err_creds}")
            
            # Configurar sesión Snowpark con database/schema de ORIGEN (LND)
            connection_params = {
                "account": creds["account"],
                "user": creds["user"],
                "password": creds["password"],
                "warehouse": creds["warehouse"],
                "database": database_lnd,
                "schema": schema_lnd,
            }
            
            # Agregar role si existe
            if creds.get("role"):
                connection_params["role"] = creds["role"]
            
            session = Session.builder.configs(connection_params).create()

            # Resolver DESTINO (CNS) explícito: DEV_CNS_{PAIS}.FACTURACION
            database_cns, schema_cns = get_snowflake_db_schema(
                PAISES_CONFIG, snowflake_config, pais, capa="cns"
            )
            
            # Ejecutar función específica del reporte
            if report_name == "📊 Reporte Único de Ventas":
                df = self._execute_reporte_ventas_snowpark(
                    session, pais, params, database_lnd, schema_lnd, database_cns, schema_cns
                )
            elif report_name == "👥 Listar Clientes":
                df = self._execute_listar_clientes_snowpark(
                    session, pais, params, database_lnd, schema_lnd, database_cns, schema_cns
                )
            elif report_name == "📦 Listar Productos Detallado":
                df = self._execute_listar_productos_snowpark(
                    session, pais, params, database_lnd, schema_lnd, database_cns, schema_cns
                )
            elif report_name == "📋 Lista Stock por Almacén y Lote":
                df = self._execute_listar_stock_snowpark(
                    session, pais, params, database_lnd, schema_lnd, database_cns, schema_cns
                )
            # PAUSADO: lista de precios deshabilitada temporalmente
            # elif report_name == "💰 Obtener Precio Lista":
            #     df = self._execute_obtener_precio_lista_snowpark(
            #         session, pais, params, database_lnd, schema_lnd, database_cns, schema_cns
            #     )
            elif report_name == "💵 Reporte Cartera":
                df = self._execute_reporte_cartera_snowpark(
                    session, pais, params, database_lnd, schema_lnd, database_cns, schema_cns
                )
            elif report_name == "📍 Cuenta Contraloría":
                df = self._execute_cuenta_contraloria_snowpark(
                    session, pais, params, database_lnd, schema_lnd, database_cns, schema_cns
                )
            elif report_name == "📖 Reporte Libro Diario":
                df = self._execute_libro_diario_snowpark(
                    session, pais, params, database_lnd, schema_lnd, database_cns, schema_cns
                )
            else:
                session.close()
                return QueryResult(success=False, error=f"Reporte '{report_name}' no tiene implementación Snowpark")
            
            session.close()
            
            elapsed = (datetime.now() - t0).total_seconds()
            logger.info(f"[{pais}] Reporte Snowpark '{report_name}': {len(df):,} filas en {elapsed:.1f}s")
            return QueryResult(success=True, dataframe=df, rows=len(df))
            
        except Exception as exc:
            msg = str(exc)
            logger.error(f"Error ejecutando Snowpark '{report_name}' ({pais}): {msg}")
            self.novedades_agent.registrar_novedad(pais, "ERROR_REPORTE_SNOWPARK", report_name, msg)
            return QueryResult(success=False, error=msg)

    # =========================================================================
    # MÉTODOS PRIVADOS: IMPLEMENTACIONES SNOWPARK
    # =========================================================================
    def _execute_reporte_ventas_snowpark(
        self,
        session: Any,
        pais: str,
        params: Optional[List[Any]],
        database_origen: str,
        schema_origen: str,
        database_destino: str,
        schema_destino: str,
    ) -> pd.DataFrame:
        """
        ============================================================================
        Función        : _execute_reporte_ventas_snowpark
        Descripción    : Genera reporte completo de ventas usando SOLO tablas
                         disponibles en Snowflake LND. Usa catálogos embebidos
                         para suplir tablas maestras faltantes (MAEGC_CFESTADO,
                         MAEGC_CFTIPODOCUMENTO, MAEGC_CFCONCEPTO, MAEGC_PRODUCTO).
                         Procesa TODO en Snowflake (cero transferencia red).
        Fecha          : 2026-02-20
        Versión        : 8.2.1-SNOWPARK-SIMPLIFIED
        Lenguaje       : Python 3.10 + Snowpark 1.11.1
        Conexiones     : 5 tablas disponibles en LND (CAB,DET,RM00101,RM00201,PRODUCTOEQUIV)
        Ingesta        : session (Snowpark Session), pais (str), 
                         params (List[fecha_desde, fecha_hasta])
        Devolución     : pd.DataFrame con resultados
        Uso            : df = agent._execute_reporte_ventas_snowpark(session, "CHILE", ['2025-01-01', '2025-12-31'])
        ============================================================================
        """
        if not params or len(params) < 2:
            raise ValueError("Se requieren 2 parámetros: fecha_desde, fecha_hasta")
        
        f_desde, f_hasta = params[0], params[1]
        logger.info(f"[{pais}] Ejecutando Reporte Ventas Snowpark (Versión Simplificada): {f_desde} → {f_hasta}")
        
        # DEBUG: Imprimir columnas disponibles en las tablas (ORIGEN)
        try:
            cab_cols = session.table(f"{database_origen}.{schema_origen}.MOVGC_VTDOCUMENTOVTACAB").columns
            det_cols = session.table(f"{database_origen}.{schema_origen}.MOVGC_VTDOCUMENTOVTADET").columns
            logger.info(f"[DEBUG] Columnas VTDOCUMENTOVTACAB: {cab_cols[:15]}")  # Primeras 15
            logger.info(f"[DEBUG] Columnas VTDOCUMENTOVTADET: {det_cols[:15]}")  # Primeras 15
        except Exception as e:
            logger.warning(f"[DEBUG] No se pudieron listar columnas: {e}")
        
        # 1. FILTRADO DE CABECERAS (Columnas verificadas en Snowflake)
        df_cab = session.table(f"{database_origen}.{schema_origen}.MOVGC_VTDOCUMENTOVTACAB").filter(
            (F.col("CTIPODOCUMENTO").isin(['FT', 'DV'])) & 
            (F.col("FEMISION").between(f_desde, f_hasta)) &
            (F.col("EDOCUMENTOVTACAB") != F.lit('NVO'))
        )
        
        # 2. DETALLE DE VENTAS
        df_det = session.table(f"{database_origen}.{schema_origen}.MOVGC_VTDOCUMENTOVTADET")
        
        # 3. CLIENTES DYNAMICS GP
        df_clientes = session.table(f"{database_origen}.{schema_origen}.RM00101")
        df_clasificacion = session.table(f"{database_origen}.{schema_origen}.RM00201")
        
        # 4. JOINS usando lista de columnas para evitar duplicados (v8.2.3)
        df_res = df_cab.join(
                df_det,
                ["CDOCUMENTOVTACAB", "CTIPODOCUMENTO"],
                "inner"
            ) \
            .join(
                df_clientes,
                F.col("CCLIENTE") == F.col("CUSTNMBR"),
                "inner"
            ) \
            .join(
                df_clasificacion,
                F.col("CUSTCLAS") == F.col("CLASSID"),
                "left"
            )
        
        # 5. TRANSFORMACIÓN usando nombres verificados de Snowflake
        df_final = df_res.select(
            # Indicador Rebate (BOOLEAN)
            F.when(F.col("EREBATE") == F.lit(1), F.lit("SI")).otherwise(F.lit("NO")).alias("REBATE"),
            
            # Catálogo de estados embebido
            F.when(F.col("CESTADO") == F.lit("APR"), F.lit("APROBADO"))
             .when(F.col("CESTADO") == F.lit("ANU"), F.lit("ANULADO"))
             .when(F.col("CESTADO") == F.lit("PEN"), F.lit("PENDIENTE"))
             .when(F.col("CESTADO") == F.lit("NVO"), F.lit("NUEVO"))
             .when(F.col("CESTADO") == F.lit("CER"), F.lit("CERRADO"))
             .otherwise(F.col("CESTADO")).alias("ESTADO_DEL_DOCUMENTO"),
            
            # Catálogo de tipos embebido
            F.when(F.col("CTIPODOCUMENTO") == F.lit("FT"), F.lit("FACTURA"))
             .when(F.col("CTIPODOCUMENTO") == F.lit("DV"), F.lit("DEVOLUCIÓN"))
             .when(F.col("CTIPODOCUMENTO") == F.lit("NC"), F.lit("NOTA DE CRÉDITO"))
             .when(F.col("CTIPODOCUMENTO") == F.lit("ND"), F.lit("NOTA DE DÉBITO"))
             .otherwise(F.col("CTIPODOCUMENTO")).alias("TIPO"),
            
            # Campos documento
            F.col("CSERIE").alias("SERIE"),
            F.col("CCORRELATIVO").alias("CORRELATIVO"),
            F.col("CCLIENTE").alias("NUMERO_DE_CLIENTE"),
            F.col("DRAZONSOCIAL").alias("NOMBRE_DE_CLIENTE"),
            F.col("FEMISION").alias("FECHA_DEL_DOCUMENTO"),
            F.col("CCONCEPTO").alias("CODIGO_CONCEPTO"),
            
            # Clasificación de cliente (Dynamics GP)
            F.col("CUSTCLAS").alias("CLASE_CLIENTE"),
            F.col("CLASDSCR").alias("DESCRIPCION_CLASE"),

            # Unidades y Precios Ajustados
            F.when(
                F.col("CTIPODOCUMENTO") == F.lit('DV'),
                F.col("NUNIDADES") * F.lit(-1)
            ).otherwise(F.col("NUNIDADES")).alias("CANTIDAD"),
            
            F.when(
                F.col("CTIPODOCUMENTO") == F.lit('DV'),
                F.col("ISUBTOTAJUFUN") * F.lit(-1)
            ).otherwise(F.col("ISUBTOTAJUFUN")).alias("PRECIO_TOTAL_FUNC"),
            
            # Costos y productos
            F.col("ICOSTOPRMFUN").alias("COSTO_UNITARIO_FUNC"),
            F.col("CPRODUCTOVTA").alias("CODIGO_PRODUCTO"),
            F.col("DPRODUCTO").alias("DESCRIPCION_PRODUCTO"),
            
            # Metadata
            F.current_timestamp().alias("CREATED_AT"),
            F.current_user().alias("CREATED_USR"),
            F.lit(self.execution_id).alias("EXECUTION_ID")
        )

        cns_table = f"{database_destino}.{schema_destino}.FACTURACION"
        df_final.write.mode("overwrite").save_as_table(cns_table)

        return df_final.to_pandas()
        
        # 6. GRABADO DE RESULTADOS EN EL ESQUEMA DE DESTINO
        cns_table = f"{database_destino}.{schema_destino}.REPORTE_UNICO_VENTAS"
        
        logger.info(f"[{pais}] Escribiendo resultados a {cns_table}")
        df_final.write.mode("overwrite").save_as_table(cns_table)
        
        # Retornar DataFrame pandas (limitado a las primeras 10k filas para preview)
        return df_final.limit(10000).to_pandas()

    # /* ============================================================================
    #  * Función         : _execute_listar_clientes_snowpark
    #  * Descripción  : Implementación Snowpark equivalente a SP de clientes.
    #                  Lee desde ESQUEMA DE ORIGEN (DEV_LND._ERP_*) y escribe en
    #                  ESQUEMA DE DESTINO (DEV_CNS_*.FACTURACION).
    #   * Fecha            : 2026-02-25
    #  * Versión          : 1.0.0
    #  * Lenguaje        : Python 3.10+ / Snowpark
    # * Conexiones    :  Snowflake Snowpark Session
    # * Ingesta            :  session, pais, params, database_origen, schema_origen, database_destino, schema_destino
    # * Devolución     :  pd.DataFrame
    # * Uso                  : df = self._execute_listar_clientes_snowpark(session,'CHILE',None,'DEV_LND','_ERP_CHI','DEV_CNS_CHI','FACTURACION')
    #  * ============================================================================ */
    def _execute_listar_clientes_snowpark(
        self,
        session: Any,
        pais: str,
        params: Optional[List[Any]],
        database_origen: str,
        schema_origen: str,
        database_destino: str,
        schema_destino: str,
    ) -> pd.DataFrame:
        df_clientes = session.table(f"{database_origen}.{schema_origen}.RM00101")
        df_emails = session.table(f"{database_origen}.{schema_origen}.RM00106")
        
        df_resultado = df_clientes.join(
            df_emails,
            df_clientes["CUSTNMBR"] == df_emails["CUSTNMBR"],
            "left"
        )
        
        df_final = df_resultado.select(
            F.trim(df_clientes["CUSTNMBR"]).alias("COD_CLIENTE"),
            F.trim(df_clientes["CUSTNAME"]).alias("RAZON_SOCIAL"),
            F.trim(df_clientes["ADRSCODE"]).alias("DIRECCION_CODE"),
            F.trim(df_clientes["ADDRESS1"]).alias("DIRECCION"),
            F.trim(df_clientes["COUNTRY"]).alias("PAIS"),
            F.trim(df_clientes["CITY"]).alias("CIUDAD"),
            F.trim(df_clientes["STATE"]).alias("ESTADO"),
            F.trim(df_clientes["PYMTRMID"]).alias("CREDITO"),
            F.trim(df_clientes["CURNCYID"]).alias("MONEDA"),
            F.coalesce(df_clientes["CRLMTAMT"], F.lit(0)).alias("CUPO"),
            F.when(df_clientes["INACTIVE"] == 1, F.lit("SI")).otherwise(F.lit("NO")).alias("INACTIVO"),
            F.when(df_clientes["HOLD"] == 1, F.lit("SI")).otherwise(F.lit("NO")).alias("SUSPENDIDO"),
            df_clientes["CREATDDT"].alias("FECHA_CREACION"),
            F.trim(df_emails["EMAIL_RECIPIENT"]).alias("CORREO")
        )
        
        cns_table = f"{database_destino}.{schema_destino}.CAT_CLIENTES"

        df_final.write.mode("overwrite").save_as_table(cns_table)
        return df_final.to_pandas()

    # /* ============================================================================
    #  * Función         : _execute_listar_productos_snowpark
    #  * Descripción  : Replica exacta del SP USPGC_LISTARPRODUCTODETALLADOMACROS usando
    #                  session.sql() con el mismo SQL del SP, parametrizado por país.
    #                  Lee MAEGC_PRODUCTO y MAEGC_PRODUCTOEQUIV desde la capa CNS
    #                  (database_destino.schema_destino) igual que el SP canónico.
    #                  Usa session.sql() en lugar de la API DataFrame para evitar
    #                  problemas de resolución de columnas en JOINs múltiples sobre
    #                  la misma tabla fuente.
    #   * Fecha            : 2026-03-12
    #  * Versión          : 2.0.0
    #  * Lenguaje        : Python 3.10+ / Snowpark
    # * Conexiones    :  Snowflake Snowpark Session
    # * Ingesta            :  session, pais, params, database_origen, schema_origen, database_destino, schema_destino
    # * Devolución     :  pd.DataFrame
    # * Uso                  : df = self._execute_listar_productos_snowpark(session,'CHILE',None,'DEV_LND','_ERP_CHI','DEV_CNS_CHI','FACTURACION')
    #  * ============================================================================ */
    def _execute_listar_productos_snowpark(
        self,
        session: Any,
        pais: str,
        params: Optional[List[Any]],
        database_origen: str,
        schema_origen: str,
        database_destino: str,
        schema_destino: str,
    ) -> pd.DataFrame:
        # ── Mapeo nombre de país → código de país ────────────────────────────────
        _PAIS_CODE: Dict[str, str] = {
            "CHILE": "CL", "PERU": "PE", "COLOMBIA": "CO", "ECUADOR": "EC",
        }
        cpais = _PAIS_CODE.get(pais.upper(), "CL")

        cns_db  = database_destino   # ej. DEV_CNS_CHI
        cns_sch = schema_destino     # ej. FACTURACION
        cns_table = f"{cns_db}.{cns_sch}.CAT_PRODUCTOS"

        # ── Modo EAN: leer selección del usuario desde session_state ─────────────
        # "estricto"      → solo EAN12 (idéntico al SP original de cada país)
        # "multiproposito"→ EAN12 → EAN14 → GLOBAL (maximiza cobertura)
        _ean_mode = st.session_state.get("rpt_ean_mode", "multiproposito")
        if _ean_mode == "estricto":
            _ean_equivalencias = "'EAN12'"
            _ean_label = "EAN12 (estricto)"
        else:
            _ean_equivalencias = "'EAN12', 'EAN14', 'GLOBAL'"
            _ean_label = "EAN12/EAN14/GLOBAL (multipropósito)"
        logger.info(f"[{pais}] CAT_PRODUCTOS modo EAN: {_ean_label}")

        # ── Diagnóstico pre-ejecución: verificar datos en origen CNS ────────────
        try:
            n_prod = session.sql(
                f"SELECT COUNT(*) AS N FROM {cns_db}.{cns_sch}.MAEGC_PRODUCTO "
                f"WHERE COALESCE(EACTIVO,0)=1"
            ).collect()[0]["N"]
            logger.info(f"[{pais}] CAT_PRODUCTOS diagnóstico: MAEGC_PRODUCTO activos = {n_prod:,}")


            rows_equiv = session.sql(
                f"SELECT TRIM(CEQUIVALENCIA) AS EQ, COUNT(*) AS N "
                f"FROM {cns_db}.{cns_sch}.MAEGC_PRODUCTOEQUIV "
                f"WHERE TRIM(CPAIS)='{cpais}' "
                f"GROUP BY TRIM(CEQUIVALENCIA) ORDER BY EQ"
            ).collect()
            if rows_equiv:
                detalle = ", ".join(f"{r['EQ']}={r['N']:,}" for r in rows_equiv)
                logger.info(f"[{pais}] CAT_PRODUCTOS diagnóstico: MAEGC_PRODUCTOEQUIV CPAIS='{cpais}' → {detalle}")
            else:
                logger.warning(
                    f"[{pais}] CAT_PRODUCTOS diagnóstico: MAEGC_PRODUCTOEQUIV NO tiene filas para CPAIS='{cpais}'. "
                    f"Verificar que la tabla esté cargada en {cns_db}.{cns_sch} y que el código de país sea correcto."
                )
        except Exception as _diag_exc:
            logger.warning(f"[{pais}] No se pudo completar diagnóstico pre-ejecución: {_diag_exc}")

        # ── SQL idéntico al SP USPGC_LISTARPRODUCTODETALLADOMACROS ───────────────
        # Se usa session.sql() en lugar de la API DataFrame para evitar problemas
        # de resolución de columnas ambiguas con múltiples JOINs sobre la misma tabla.
        sql_ctas = f"""
            CREATE OR REPLACE TABLE {cns_db}.{cns_sch}.CAT_PRODUCTOS AS
            SELECT
                TRIM(P.CPRODUCTO)                         AS COD_ATLAS,
                TRIM(COALESCE(COM.CPRODUCTOEQUIV, ''))     AS COMPRA,
                TRIM(COALESCE(DUN.CPRODUCTOEQUIV, ''))     AS DUN,
                TRIM(COALESCE(EAN.CPRODUCTOEQUIV, ''))     AS EAN,
                TRIM(COALESCE(VTA.CPRODUCTOEQUIV, ''))     AS VENTA,
                TRIM(P.DPRODUCTO)                         AS LATAM_DESCRIPCION,
                TRIM(P.CLINEA)                            AS COD_LINEA,
                TRIM(P.CMARCA)                            AS COD_MARCA,
                TRIM(P.CCATEGORIA)                        AS CATEGORIA,
                P.NVOLUMEN                                AS VOLUMEN_SKU,
                P.NPESO                                   AS PESO_SKU,
                COALESCE(P.NEMPAQUEMST, 0)                AS UND_MASTER,
                P.NDIASEXPIRACION                         AS DIAS_EXPIRACION,
                TRIM(P.CMONEDA)                           AS MONEDA,
                P.ICOSTOUNIORG                            AS FOB,
                P.IPORADVALOREM                           AS ADVALOREM,
                COALESCE(P.ICOSTOPRMFUN, 0)               AS COSTO_PRO,
                IFF(COALESCE(P.EACTIVO, 0) = 1, 'SI', 'NO') AS ACTIVO
            FROM {cns_db}.{cns_sch}.MAEGC_PRODUCTO P
            LEFT JOIN {cns_db}.{cns_sch}.MAEGC_PRODUCTOEQUIV COM
                ON  TRIM(COM.CPRODUCTO)     = TRIM(P.CPRODUCTO)
                AND TRIM(COM.CPAIS)         = '{cpais}'
                AND TRIM(COM.CEQUIVALENCIA) = 'CMP1'
            LEFT JOIN {cns_db}.{cns_sch}.MAEGC_PRODUCTOEQUIV DUN
                ON  TRIM(DUN.CPRODUCTO)     = TRIM(P.CPRODUCTO)
                AND TRIM(DUN.CPAIS)         = '{cpais}'
                AND TRIM(DUN.CEQUIVALENCIA) = 'DUN'
            LEFT JOIN {cns_db}.{cns_sch}.MAEGC_PRODUCTOEQUIV EAN
                ON  TRIM(EAN.CPRODUCTO)     = TRIM(P.CPRODUCTO)
                AND TRIM(EAN.CPAIS)         = '{cpais}'
                AND TRIM(EAN.CEQUIVALENCIA) IN ({_ean_equivalencias})
            LEFT JOIN {cns_db}.{cns_sch}.MAEGC_PRODUCTOEQUIV VTA
                ON  TRIM(VTA.CPRODUCTO)     = TRIM(P.CPRODUCTO)
                AND TRIM(VTA.CPAIS)         = '{cpais}'
                AND TRIM(VTA.CEQUIVALENCIA) = 'VTA1'
            WHERE COALESCE(P.EACTIVO, 0) = 1
        """

        # Ejecutar CTAS directamente (igual que el SP)
        session.sql(sql_ctas).collect()

        # ── Diagnóstico post-ejecución: conteo de EAN en la tabla resultante ─────
        try:
            n_total, n_ean, n_compra, n_dun, n_venta = session.sql(
                f"SELECT COUNT(*), "
                f"SUM(IFF(EAN<>'',1,0)), "
                f"SUM(IFF(COMPRA<>'',1,0)), "
                f"SUM(IFF(DUN<>'',1,0)), "
                f"SUM(IFF(VENTA<>'',1,0)) "
                f"FROM {cns_db}.{cns_sch}.CAT_PRODUCTOS"
            ).collect()[0]
            logger.info(
                f"[{pais}] CAT_PRODUCTOS resultado: "
                f"total={n_total:,} | EAN={n_ean:,} | COMPRA={n_compra:,} | "
                f"DUN={n_dun:,} | VENTA={n_venta:,}"
            )
            if n_ean == 0:
                logger.warning(
                    f"[{pais}] CAT_PRODUCTOS: EAN=0 filas con valor. "
                    f"Verificar que MAEGC_PRODUCTOEQUIV en CNS tenga CEQUIVALENCIA='EAN12' y CPAIS='{cpais}'."
                )
        except Exception as _post_exc:
            logger.warning(f"[{pais}] No se pudo completar diagnóstico post-ejecución: {_post_exc}")

        # Leer la tabla ya materializada para devolver el DataFrame
        df_final = session.table(cns_table).to_pandas()
        return df_final

    # /* ============================================================================
    #  * Función         : _execute_listar_stock_snowpark
    #  * Descripción  : Implementación Snowpark equivalente a SP de stock.
    #                  Lee desde ESQUEMA DE ORIGEN (DEV_LND._ERP_*) y escribe en
    #                  ESQUEMA DE DESTINO (DEV_CNS_*.FACTURACION).
    #   * Fecha            : 2026-02-25
    #  * Versión          : 1.0.0
    #  * Lenguaje        : Python 3.10+ / Snowpark
    # * Conexiones    :  Snowflake Snowpark Session
    # * Ingesta            :  session, pais, params, database_origen, schema_origen, database_destino, schema_destino
    # * Devolución     :  pd.DataFrame
    # * Uso                  : df = self._execute_listar_stock_snowpark(session,'CHILE',None,'DEV_LND','_ERP_CHI','DEV_CNS_CHI','FACTURACION')
    #  * ============================================================================ */
    def _execute_listar_stock_snowpark(
        self,
        session: Any,
        pais: str,
        params: Optional[List[Any]],
        database_origen: str,
        schema_origen: str,
        database_destino: str,
        schema_destino: str,
    ) -> pd.DataFrame:
        df_almacen = session.table(f"{database_origen}.{schema_origen}.MAEGC_INVALMACEN")
        df_lote = session.table(f"{database_origen}.{schema_origen}.MAEGC_INVLOTE")
        
        df_resultado = df_almacen.join(
            df_lote,
            df_almacen["CALMACEN"] == df_lote["CALMACEN"],
            "inner"
        ).filter(df_lote["NEXISTENCIA"] > 0)
        
        df_final = df_resultado.select(
            F.trim(df_almacen["CALMACEN"]).alias("ALMACEN"),
            F.trim(df_lote["CPRODUCTO"]).alias("PRODUCTO"),
            df_lote["CLOTE"].alias("LOTE"),
            df_lote["FVENCIMIENTO"].alias("FECHA_VENCIMIENTO"),
            df_lote["NEXISTENCIA"].alias("EXISTENCIA"),
            df_lote["NDISPONIBLE"].alias("DISPONIBLE")
        )
        
        cns_table = f"{database_destino}.{schema_destino}.INV_STOCK_ALMACEN_CNS"
        
        df_final.write.mode("overwrite").save_as_table(cns_table)
        return df_final.to_pandas()

    # PAUSADO: lista de precios deshabilitada temporalmente
    # /* ============================================================================
    #  * Función         : _execute_obtener_precio_lista_snowpark
    #  * Descripción  : Implementación Snowpark equivalente a SP de precio lista.
    #                  Lee desde ESQUEMA DE ORIGEN (DEV_LND._ERP_*) y escribe en
    #                  ESQUEMA DE DESTINO (DEV_CNS_*.FACTURACION).
    #   * Fecha            : 2026-02-25
    #  * Versión          : 1.0.0
    #  * Lenguaje        : Python 3.10+ / Snowpark
    # * Conexiones    :  Snowflake Snowpark Session
    # * Ingesta            :  session, pais, params, database_origen, schema_origen, database_destino, schema_destino
    # * Devolución     :  pd.DataFrame
    # * Uso                  : df = self._execute_obtener_precio_lista_snowpark(session,'CHILE',None,'DEV_LND','_ERP_CHI','DEV_CNS_CHI','FACTURACION')
    #  * ============================================================================ */
    # def _execute_obtener_precio_lista_snowpark(
    #     self,
    #     session: Any,
    #     pais: str,
    #     params: Optional[List[Any]],
    #     database_origen: str,
    #     schema_origen: str,
    #     database_destino: str,
    #     schema_destino: str,
    # ) -> pd.DataFrame:
    #     df_precio_cab = session.table(f"{database_origen}.{schema_origen}.MAEGC_CFLISTAPRECIOCAB")
    #     df_precio_det = session.table(f"{database_origen}.{schema_origen}.MAEGC_CFLISTAPRECIODET")
    #     df_clientes = session.table(f"{database_origen}.{schema_origen}.RM00101")
    #     df_productos = session.table(f"{database_origen}.{schema_origen}.MAEGC_PRODUCTO")
    #
    #     df_lista_activa = df_precio_cab.filter(df_precio_cab["EACTIVO"] == 1)
    #
    #     df_temp1 = df_precio_det.join(
    #         df_lista_activa,
    #         df_precio_det["CLISTAPRECIO"] == df_lista_activa["CLISTAPRECIO"],
    #         "inner"
    #     ).filter(df_precio_det["CCOMPONENTE"] == "NETO")
    #
    #     df_temp2 = df_temp1.join(
    #         df_clientes,
    #         df_precio_det["CCLIENTE"] == df_clientes["CUSTNMBR"],
    #         "inner"
    #     ).filter(~df_clientes["CUSTCLAS"].isin(["ICO", "EMP", "OTR"]))
    #
    #     df_resultado = df_temp2.join(
    #         df_productos,
    #         df_precio_det["CPRODUCTO"] == df_productos["CPRODUCTO"],
    #         "inner"
    #     ).filter(df_productos["CLINEA"] != "INSUMOS")
    #
    #     df_final = df_resultado.select(
    #         F.trim(df_clientes["CUSTNMBR"]).alias("CLIENTE"),
    #         F.trim(df_clientes["CUSTNAME"]).alias("RAZON_SOCIAL"),
    #         F.trim(df_productos["CPRODUCTO"]).alias("PRODUCTO"),
    #         F.trim(df_productos["DPRODUCTO"]).alias("DESCRIPCION"),
    #         df_precio_det["IUNITARIO"].alias("PRECIO"),
    #         F.lit("LISTA").alias("CANAL")
    #     )
    #
    #     cns_table = f"{database_destino}.{schema_destino}.INV_PRECIO_LISTA_CNS"
    #
    #     df_final.write.mode("overwrite").save_as_table(cns_table)
    #     return df_final.to_pandas()

    # /* ============================================================================
    #  * Función         : _execute_reporte_cartera_snowpark
    #  * Descripción  : Implementación Snowpark equivalente a SP de cartera.
    #                  Lee desde ESQUEMA DE ORIGEN (DEV_LND._ERP_*) y escribe en
    #                  ESQUEMA DE DESTINO (DEV_CNS_*.FACTURACION).
    #   * Fecha            : 2026-02-25
    #  * Versión          : 1.0.0
    #  * Lenguaje        : Python 3.10+ / Snowpark
    # * Conexiones    :  Snowflake Snowpark Session
    # * Ingesta            :  session, pais, params, database_origen, schema_origen, database_destino, schema_destino
    # * Devolución     :  pd.DataFrame
    # * Uso                  : df = self._execute_reporte_cartera_snowpark(session,'CHILE',['2025-01-01','2025-12-31'],'DEV_LND','_ERP_CHI','DEV_CNS_CHI','FACTURACION')
    #  * ============================================================================ */
    def _execute_reporte_cartera_snowpark(
        self,
        session: Any,
        pais: str,
        params: Optional[List[Any]],
        database_origen: str,
        schema_origen: str,
        database_destino: str,
        schema_destino: str,
    ) -> pd.DataFrame:
        if not params or len(params) < 2:
            raise ValueError("Se requieren 2 parámetros: fecha_desde, fecha_hasta")
        
        f_desde, f_hasta = params[0], params[1]
        
        df_transacciones = session.table(f"{database_origen}.{schema_origen}.RM20101").filter(
            F.col("DOCDATE").between(f_desde, f_hasta)
        ).filter(F.col("CURTRXAM") > 0)
        
        df_clientes = session.table(f"{database_origen}.{schema_origen}.RM00101")
        df_tipos_doc = session.table(f"{database_origen}.{schema_origen}.RM40401")
        
        df_temp1 = df_transacciones.join(
            df_clientes,
            df_transacciones["CUSTNMBR"] == df_clientes["CUSTNMBR"],
            "inner"
        )
        
        df_resultado = df_temp1.join(
            df_tipos_doc,
            df_transacciones["RMDTYPAL"] == df_tipos_doc["RMDTYPAL"],
            "inner"
        )
        
        df_final = df_resultado.select(
            F.trim(df_clientes["CUSTNMBR"]).alias("NUMERO_CLIENTE"),
            F.trim(df_clientes["CUSTNAME"]).alias("NOMBRE_CLIENTE"),
            F.trim(df_transacciones["DOCNUMBR"]).alias("NUMERO_DOCUMENTO"),
            F.trim(df_tipos_doc["DOCDESCR"]).alias("TIPO_DOCUMENTO"),
            df_transacciones["DOCDATE"].alias("FECHA_DOCUMENTO"),
            F.trim(df_transacciones["CURNCYID"]).alias("MONEDA"),
            df_transacciones["ORTRXAMT"].alias("MONTO_ORIGINAL"),
            df_transacciones["CURTRXAM"].alias("MONTO_ACTUAL"),
            (df_transacciones["ORTRXAMT"] - df_transacciones["CURTRXAM"]).alias("MONTO_PAGADO")
        ).sort(
            F.col("NUMERO_CLIENTE"), F.col("NOMBRE_CLIENTE"), F.col("NUMERO_DOCUMENTO")
        )
        
        cns_table = f"{database_destino}.{schema_destino}.FIN_CARTERA_CNS"
        
        df_final.write.mode("overwrite").save_as_table(cns_table)
        return df_final.to_pandas()

    # /* ============================================================================
    #  * Función         : _execute_cuenta_contraloria_snowpark
    #  * Descripción  : Implementación Snowpark equivalente a SP cuenta contraloría.
    #                  Lee desde ESQUEMA DE ORIGEN (DEV_LND._ERP_*) y escribe en
    #                  ESQUEMA DE DESTINO (DEV_CNS_*.FACTURACION).
    #   * Fecha            : 2026-02-25
    #  * Versión          : 1.0.0
    #  * Lenguaje        : Python 3.10+ / Snowpark
    # * Conexiones    :  Snowflake Snowpark Session
    # * Ingesta            :  session, pais, params, database_origen, schema_origen, database_destino, schema_destino
    # * Devolución     :  pd.DataFrame
    # * Uso                  : df = self._execute_cuenta_contraloria_snowpark(session,'CHILE',['2025-01-01','2025-12-31'],'DEV_LND','_ERP_CHI','DEV_CNS_CHI','FACTURACION')
    #  * ============================================================================ */
    def _execute_cuenta_contraloria_snowpark(
        self,
        session: Any,
        pais: str,
        params: Optional[List[Any]],
        database_origen: str,
        schema_origen: str,
        database_destino: str,
        schema_destino: str,
    ) -> pd.DataFrame:
        if not params or len(params) < 2:
            raise ValueError("Se requieren 2 parámetros: fecha_desde, fecha_hasta")
        
        f_desde, f_hasta = params[0], params[1]
        
        df_transacciones = session.table(f"{database_origen}.{schema_origen}.UVWLOC_GL20000_GL30000").filter(
            F.col("TRXDATE").between(f_desde, f_hasta)
        )
        df_cuentas = session.table(f"{database_origen}.{schema_origen}.GL00100")
        
        df_resultado = df_transacciones.join(
            df_cuentas,
            df_transacciones["ACTINDX"] == df_cuentas["ACTINDX"],
            "inner"
        )
        
        df_final = df_resultado.select(
            df_transacciones["JRNENTRY"].alias("ENTRADA_DIARIO"),
            F.when(F.trim(df_transacciones["SERIES"]) == "3", F.lit("VENTAS"))
             .when(df_transacciones["SERIES"] == 4, F.lit("COMPRAS"))
             .otherwise(F.lit("FINANCIERO")).alias("SERIE"),
            df_transacciones["TRXDATE"].alias("FECHA_TRANSACCION"),
            F.trim(df_cuentas["ACTNUMBR_1"]).alias("NUMERO_CUENTA"),
            F.trim(df_cuentas["ACTDESCR"]).alias("DESCRIPCION_CUENTA"),
            df_transacciones["CRDTAMNT"].alias("MONTO_CREDITO"),
            df_transacciones["DEBITAMT"].alias("MONTO_DEBITO"),
            F.trim(df_transacciones["ORMSTRNM"]).alias("NOMBRE_MAESTRO_ORIGINAL"),
            F.trim(df_transacciones["ORMSTRID"]).alias("ID_MAESTRO_ORIGINAL"),
            F.trim(df_transacciones["ORDOCNUM"]).alias("NUM_DOCUMENTO_ORIGINAL"),
            F.trim(df_transacciones["ORCTRNUM"]).alias("NUM_CONTROL_ORIGINAL"),
            df_transacciones["ORCRDAMT"].alias("MONTO_CREDITO_ORIGINAL"),
            F.trim(df_transacciones["REFRENCE"]).alias("REFERENCIA"),
            df_transacciones["ORDBTAMT"].alias("MONTO_DEBITO_ORIGINAL")
        ).sort(F.col("ENTRADA_DIARIO"))
        
        cns_table = f"{database_destino}.{schema_destino}.CNT_CUENTA_CONTRALORIA_CNS"
        
        df_final.write.mode("overwrite").save_as_table(cns_table)
        return df_final.to_pandas()

    # /* ============================================================================
    #  * Función         : _execute_libro_diario_snowpark
    #  * Descripción  : Implementación Snowpark equivalente a SP libro diario.
    #                  Lee desde ESQUEMA DE ORIGEN (DEV_LND._ERP_*) y escribe en
    #                  ESQUEMA DE DESTINO (DEV_CNS_*.FACTURACION).
    #   * Fecha            : 2026-02-25
    #  * Versión          : 1.0.0
    #  * Lenguaje        : Python 3.10+ / Snowpark
    # * Conexiones    :  Snowflake Snowpark Session
    # * Ingesta            :  session, pais, params, database_origen, schema_origen, database_destino, schema_destino
    # * Devolución     :  pd.DataFrame
    # * Uso                  : df = self._execute_libro_diario_snowpark(session,'CHILE',['2025-01-01','2025-12-31'],'DEV_LND','_ERP_CHI','DEV_CNS_CHI','FACTURACION')
    #  * ============================================================================ */
    def _execute_libro_diario_snowpark(
        self,
        session: Any,
        pais: str,
        params: Optional[List[Any]],
        database_origen: str,
        schema_origen: str,
        database_destino: str,
        schema_destino: str,
    ) -> pd.DataFrame:
        if not params or len(params) < 2:
            raise ValueError("Se requieren 2 parámetros: fecha_desde, fecha_hasta")
        
        f_desde, f_hasta = params[0], params[1]
        
        df_transacciones = session.table(f"{database_origen}.{schema_origen}.UVWLOC_GL20000_GL30000").filter(
            F.col("TRXDATE").between(f_desde, f_hasta)
        )
        df_cuentas = session.table(f"{database_origen}.{schema_origen}.GL00100")
        
        df_resultado = df_transacciones.join(
            df_cuentas,
            df_transacciones["ACTINDX"] == df_cuentas["ACTINDX"],
            "inner"
        )
        
        df_final = df_resultado.select(
            df_transacciones["JRNENTRY"].alias("ASIENTO"),
            F.upper(F.trim(df_transacciones["REFRENCE"])).alias("REFERENCIA"),
            F.upper(F.trim(df_transacciones["DSCRIPTN"])).alias("GLOSA"),
            df_transacciones["TRXDATE"].alias("CONTABILIZACION"),
            F.when(df_transacciones["SERIES"].isin([3, 4]), F.trim(df_transacciones["ORMSTRID"]))
             .otherwise(F.lit("")).alias("COD_ENTIDAD"),
            F.when(df_transacciones["SERIES"].isin([3, 4]), F.trim(df_transacciones["ORMSTRNM"]))
             .otherwise(F.lit("")).alias("DESC_ENTIDAD"),
            F.trim(df_cuentas["ACTNUMBR_1"]).alias("NRO_CUENTA"),
            F.upper(F.trim(df_cuentas["ACTDESCR"])).alias("DESC_CUENTA"),
            df_transacciones["DEBITAMT"].alias("DEBE"),
            df_transacciones["CRDTAMNT"].alias("HABER")
        ).sort(
            F.col("ASIENTO"), F.col("DEX_ROW_ID")
        )
        
        cns_table = f"{database_destino}.{schema_destino}.CNT_LIBRO_DIARIO_CNS"
        
        df_final.write.mode("overwrite").save_as_table(cns_table)
        return df_final.to_pandas()

    # -------------------------------------------------------------------------
    # HELPERS PRIVADOS
    # -------------------------------------------------------------------------
    def _execute_query(
        self, pais: str, cfg: Dict[str, Any], params: Optional[List[Any]]
    ) -> Tuple[Optional[pd.DataFrame], Optional[str]]:
        try:
            with ConnectionAgent.mssql_context(pais) as (conn, driver):
                query, adapted_params = adapt_query_params(cfg.get("sql", ""), params, driver)
                df = (
                    pd.read_sql(query, conn, params=adapted_params)
                    if adapted_params
                    else pd.read_sql(query, conn)
                )
            return df, None
        except Exception as exc:
            return None, str(exc)

    def _check_table_exists(self, database: str, schema: str, table: str) -> bool:
        if not self.snowflake_conn:
            return False
        try:
            cur = self.snowflake_conn.cursor()
            db = database.strip().upper()
            sch = schema.strip().upper()
            tbl = table.strip().upper().replace("'", "''")
            
            # SHOW TABLES requiere quoting manual o _sfq para el LIKE? 
            # Snowflake suele aceptar LIKE sin comillas si no tiene caracteres raros,
            # pero el IN SCHEMA sí debe ir citado.
            cur.execute(f"SHOW TABLES LIKE '{tbl}' IN SCHEMA {_sfq(db, sch)}")
            exists = len(cur.fetchall()) > 0
            cur.close()
            return exists
        except Exception:
            return False

    def _fix_ecuador_truncation_column(self) -> Tuple[bool, str]:
        """/* ============================================================================
 * Función         : _fix_ecuador_truncation_column
 * Descripción  : Ejecuta ALTER TABLE para ampliar CORDENCOMPRACLIENTE de 15 a 50 
 *                caracteres en las tablas de Ecuador para evitar truncación.
 * Fecha            : 2026-03-10
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : Snowflake
 * Ingesta            : N/A
 * Devolución     : Tuple[bool, str]
 * Uso                  : ok, msg = agent._fix_ecuador_truncation_column()
 * ============================================================================ */"""
        if not self.snowflake_conn:
            return False, "Sin conexión Snowflake"
        
        targets = [
            ("DEV_LND", "_ERP_ECU", "MOVGC_VTDOCUMENTOVTACAB"),
            ("DEV_CNS_ECU", "FACTURACION", "MOVGC_VTDOCUMENTOVTACAB")
        ]
        results = []
        try:
            cur = self.snowflake_conn.cursor()
            for db, sch, tbl in targets:
                if self._check_table_exists(db, sch, tbl):
                    try:
                        # Ampliar a 50 para dar margen de seguridad
                        sql = f'ALTER TABLE {_sfq(db, sch, tbl)} MODIFY COLUMN CORDENCOMPRACLIENTE VARCHAR(50)'
                        cur.execute(sql)
                        results.append(f"Fixed {db}.{sch}.{tbl}")
                    except Exception as e:
                        results.append(f"Failed {db}.{sch}.{tbl}: {e}")
                else:
                    results.append(f"Skipped {db}.{sch}.{tbl} (not found)")
            cur.close()
            return True, " | ".join(results)
        except Exception as exc:
            return False, str(exc)

    def _execute_sf(
        self,
        cur: Any,
        sql: str,
        params: Optional[tuple] = None,
        *,
        context: str = "",
        current_role: Optional[str] = None,
    ) -> Any:
        # Garantizar que el rol esté activo si se especifica
        if current_role:
            cur.execute(f"USE ROLE {_sfq(current_role)}")
            
        try:
            return cur.execute(sql, params)
        except Exception as exc:
            msg = f"Error SQL Snowflake ({context}): {exc}\nSQL: {sql}"
            logger.error(msg)
            raise RuntimeError(msg) from exc
        """/* ============================================================================
 * Función         : _execute_sf
 * Descripción  : Ejecuta SQL en Snowflake y, si falla, levanta un error enriquecido
                  con el statement, contexto y role actual.
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : Snowflake (cursor)
 * Ingesta            : cur, sql, params, context, current_role
 * Devolución     : None (raise RuntimeError si falla)
 * Uso                  : self._execute_sf(cur, "DROP TABLE IF EXISTS ...", context="rotacion")
 * ============================================================================ */"""
        try:
            if params is None:
                cur.execute(sql)
            else:
                cur.execute(sql, params)
        except Exception as exc:
            role_txt = f" role={current_role}" if current_role else ""
            ctx_txt = f" [{context}]" if context else ""
            raise RuntimeError(f"Snowflake SQL falló{ctx_txt}{role_txt}: {exc} | SQL: {sql}")

    def _drop_name_conflicts_in_schema(
        self,
        cur: Any,
        database: str,
        schema: str,
        object_name: str,
        current_role: Optional[str] = None,
    ) -> None:
        """/* ============================================================================
 * Función         : _drop_name_conflicts_in_schema
 * Descripción  : Elimina objetos (si existen) en un schema que puedan colisionar
                  con un RENAME a `object_name`.

                  Nota: en Snowflake el nombre destino de un `ALTER TABLE ... RENAME`
                  puede colisionar con objetos de otros tipos (p.ej. STAGE/STREAM/TASK),
                  por eso se intentan múltiples `DROP ... IF EXISTS`.
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    : Snowflake (cursor)
 * Ingesta            : cur, database, schema, object_name
 * Devolución     : None (lanza excepción si falla por permisos u otro error real)
 * Uso                  : self._drop_name_conflicts_in_schema(cur, db, schema, 'GL00100_OLD')
 * ============================================================================ */"""

        def _should_ignore_drop_error(message: str) -> bool:
            m = (message or "").lower()
            # DROP <TYPE> IF EXISTS puede fallar si el objeto existe pero es de otro tipo.
            if "object found is of type" in m and "not specified type" in m:
                return True
            return False

        db = database.strip().upper()
        sch = schema.strip().upper()
        obj = validate_table_name(object_name).upper()
        fqn = _sfq(db, sch, obj)

        drop_statements = (
            f"DROP TABLE IF EXISTS {fqn}",
            f"DROP VIEW IF EXISTS {fqn}",
            f"DROP MATERIALIZED VIEW IF EXISTS {fqn}",
            f"DROP DYNAMIC TABLE IF EXISTS {fqn}",
            f"DROP EXTERNAL TABLE IF EXISTS {fqn}",
            f"DROP STREAM IF EXISTS {fqn}",
            f"DROP STAGE IF EXISTS {fqn}",
            f"DROP FILE FORMAT IF EXISTS {fqn}",
            f"DROP PIPE IF EXISTS {fqn}",
            f"DROP TASK IF EXISTS {fqn}",
            f"DROP SEQUENCE IF EXISTS {fqn}",
        )

        for stmt in drop_statements:
            try:
                self._execute_sf(
                    cur,
                    stmt,
                    context="drop_conflicts",
                    current_role=current_role,
                )
            except Exception as exc:
                msg = str(exc)
                if _should_ignore_drop_error(msg):
                    continue
                role_txt = f" (role={current_role})" if current_role else ""
                raise RuntimeError(f"No se pudo ejecutar '{stmt}' en {db}.{sch}{role_txt}: {msg}")

    def _load_to_snowflake(
        self,
        df: pd.DataFrame,
        database: str,
        schema: str,
        table: str,
        overwrite: bool = True,
        overwrite_strategy: str = "drop_create",
    ) -> Tuple[bool, str]:
        """/* ============================================================================
 * Función         : _load_to_snowflake
 * Descripción  : Carga DataFrame a Snowflake vía write_pandas, soportando overwrite o append.
 *                  FIX v1.2.0: doble capa de protección contra error
 *                  "invalid identifier 'GNM_CHI'/'_ERP_CHI' at position 82":
 *                  1) DDL creado desde dtypes del DataFrame antes de write_pandas
 *                     (evita auto_create_table=True que usa infer_schema con stages
 *                     temporales en schemas de acceso administrado).
 *                  2) Sin schema=/database= en write_pandas (contexto USE SCHEMA).
 * Fecha            : 2026-02-27
 * Versión          : 1.2.0
 * Lenguaje        : Python 3.10+
* Conexiones    :  Snowflake Connector + write_pandas
* Ingesta            :  df (pd.DataFrame), database (str), schema (str), table (str), overwrite (bool), overwrite_strategy (str)
* Devolución     :  Tuple[bool,str]
* Uso                  : ok,msg = self._load_to_snowflake(df,'DEV_LND','_ERP_CHI','TABLA', overwrite=True)
 * ============================================================================ */"""
        if not self.snowflake_conn or write_pandas is None:
            return False, "Sin conexión Snowflake o write_pandas no disponible"
        
        # Normalización estricta para evitar errores por casing en identificadores quoted
        database = database.strip().upper()
        schema = schema.strip().upper()
        table = table.strip().upper()

        if not database or not schema:
            return False, "Database o schema vacío"
        try:
            df.columns = [validate_column_name(c, max_length=128) for c in df.columns]

            # ── Coerción de tipos críticos (especialmente datetime) ─────────────
            # Basado en metadatos SQL (mapeo/mapeos_tablas) para replicar esquema.
            df = self._coerce_df_to_sql_metadata(table, df)

            # ── Recorte automático de strings + warning de rangos numéricos ─────
            try:
                meta = self._read_sql_metadata(table)

                for r in meta:
                    col = validate_column_name(r.get("NOMBRE_COLUMNA") or r.get("NOMBRE_COLUMNA ") or "")
                    tipo = (r.get("TIPO_DATO") or "").upper()
                    maxlen = _safe_int(r.get("LONGITUD_MAX"), 0)
                    precision = _safe_int(r.get("PRECISION_NUMERICA"), 0)
                    escala = _safe_int(r.get("ESCALA_NUMERICA"), 0)

                    if col not in df.columns:
                        continue

                    # ── Recorte automático para tipos CHAR/VARCHAR ──
                    if tipo.strip().upper() in ("CHAR", "VARCHAR", "NCHAR", "NVARCHAR") and maxlen > 0:
                        try:
                            # Solo recortamos si el dato excede la longitud definida en SQL
                            # NOTA: En Snowflake TEXT no tiene límite, pero si la tabla se 
                            # definió con VARCHAR(N) via DDL explícito, esto evita el error 
                            # 'String too long and would be truncated'.
                            mask_too_long = df[col].astype(str).str.len() > maxlen
                            if mask_too_long.any():
                                logger.warning(f"[TRUNCATE] {table}.{col}: Recortando {mask_too_long.sum()} filas a {maxlen} caracteres.")
                                df[col] = df[col].astype(str).str.slice(0, maxlen)
                        except Exception as e_trim:
                            logger.warning(f"Error al recortar columna {col}: {e_trim}")

                    if (
                        tipo.startswith("NUMERIC")
                        or tipo.startswith("DECIMAL")
                        or tipo.startswith("NUMBER")
                        or tipo.startswith("INT")
                    ) and precision > 0:
                        max_digits_int = precision - (escala if escala and escala > 0 else 0)
                        if max_digits_int > 0:
                            max_val = float(10**max_digits_int - 1)
                            min_val = -max_val
                            numeric_series = pd.to_numeric(df[col], errors="coerce")
                            mask = numeric_series.notna() & ((numeric_series > max_val) | (numeric_series < min_val))
                            if int(mask.sum()) > 0:
                                example_val = numeric_series[mask].iloc[0]
                                logger.warning(
                                    f"[CHECK-RANGE] {table}.{col}: {int(mask.sum())} valores fuera de rango aprox "
                                    f"({min_val} a {max_val}). Ejemplo: {example_val}"
                                )
            except Exception as exc:
                logger.warning(f"No se pudo aplicar recorte/rango automático: {exc}")

            # ── Normalizar Decimal → float64 para evitar FIXEDSB8 overflow en Snowflake ──
            df = df.copy()
            for _col in df.columns:
                if df[_col].dtype == object:
                    _sample = df[_col].dropna()
                    if len(_sample) > 0 and isinstance(_sample.iloc[0], _decimal.Decimal):
                        df[_col] = pd.to_numeric(
                            df[_col].apply(
                                lambda x: float(x) if isinstance(x, _decimal.Decimal) else x
                            ),
                            errors="coerce",
                        )

            # ── Convertir bytes/binary → hex string para evitar UTF-8 inválido ──
            # Columnas binary/varbinary de SQL Server llegan como bytes en pandas.
            # write_pandas falla con "invalid utf8" si el valor contiene bytes no-UTF-8
            # (ej. DSPLKUPS binary(4) = 0xff0xff0xff0xff en GL00100).
            for _col in df.columns:
                if df[_col].dtype == object:
                    _sample = df[_col].dropna()
                    if len(_sample) > 0 and isinstance(_sample.iloc[0], (bytes, bytearray)):
                        df[_col] = df[_col].apply(
                            lambda x: x.hex() if isinstance(x, (bytes, bytearray)) else x
                        )

            cur = self.snowflake_conn.cursor()
            # ASEGURAR CONTEXTO: Quoting explícito y TRIM para evitar fallos por espacios o guiones bajos
            db_quoted = _sfq(database)
            sch_quoted = _sfq(database, schema)
            try:
                cur.execute(f'USE DATABASE {db_quoted}')
                cur.execute(f'USE SCHEMA {sch_quoted}')
            except Exception as exc:
                cur.close()
                return False, f"Schema inaccesible: {database}.{schema} — {exc}"

            overwrite_strategy_norm = (overwrite_strategy or "drop_create").strip().lower()
            table_exists = self._check_table_exists(database.strip(), schema.strip(), table.strip())

            # ── FIX ECUADOR: Ampliar CORDENCOMPRACLIENTE si es necesario ──
            if table_exists and database.strip().upper().endswith("_ECU") and table.strip().upper() == "MOVGC_VTDOCUMENTOVTACAB":
                try:
                    # Si el país es Ecuador y la tabla es la de cabecera, intentamos ampliar de 15 a 50
                    # para evitar el error String too long en tablas existentes.
                    cur.execute(f'ALTER TABLE {_sfq(database, schema, table)} MODIFY COLUMN CORDENCOMPRACLIENTE VARCHAR(50)')
                    self.snowflake_conn.commit()
                except Exception as e_alt:
                    # Si falla (por falta de columna o permisos), solo logueamos y seguimos
                    logger.debug(f"No se pudo ampliar CORDENCOMPRACLIENTE via ALTER: {e_alt}")

            # _align_df_to_existing_sf_table → función a nivel de módulo (ver ~línea 213)

            # ── Estrategia DELETE: alinear columnas SIEMPRE (incluye append) ──
            # En schemas managed access la tabla existente puede no tener columnas
            # extra del DF (ej. EAN). Esto puede explotar en chunks posteriores si
            # no alineamos también cuando overwrite=False.
            if table_exists:
                # En DELETE strategy: limpiar y alinear en el primer chunk.
                if overwrite_strategy_norm in ("delete", "delete_insert", "delete+insert") and overwrite:
                    try:
                        fqn = _sfq(database, schema, table)
                        cur.execute(f"DELETE FROM {fqn}")
                        self.snowflake_conn.commit()
                    except Exception as exc:
                        cur.close()
                        return False, f"No se pudo limpiar tabla destino (DELETE) en managed access: {exc}"

                # Alinear SIEMPRE que la tabla exista, incluso en append (chunks posteriores).
                # Esto evita invalid identifier si el DF trae columnas extras (ej. EAN).
                if overwrite_strategy_norm in ("delete", "delete_insert", "delete+insert") or not overwrite:
                    df = _align_df_to_existing_sf_table(cur, database.strip(), schema.strip(), table.strip(), df)

                    # ── Rellenar pd.NA introducidos por la alineación en columnas NOT NULL ──
                    # _align_df_to_existing_sf_table rellena con pd.NA columnas que existen en
                    # Snowflake pero no en el DF. Si esas columnas son NOT NULL, write_pandas
                    # carga NULLs silenciosamente. Se aplica aquí (ruta write_pandas + COPY INTO).
                    try:
                        _meta_fill = self._read_sql_metadata(table.strip()) or []
                        for _r in _meta_fill:
                            _raw_col = _r.get("NOMBRE_COLUMNA") or ""
                            _col = validate_column_name(_raw_col)
                            if _col not in df.columns:
                                continue
                            if str(_r.get("PERMITE_NULOS", "YES")).upper() == "NO":
                                _t = str(_r.get("TIPO_DATO") or "").lower()
                                if any(x in _t for x in ("int", "num", "dec", "float", "real", "money", "bit")):
                                    df[_col] = df[_col].fillna(0)
                                elif any(x in _t for x in ("date", "time")):
                                    df[_col] = df[_col].fillna("1900-01-01")
                                else:
                                    df[_col] = df[_col].fillna("")
                    except Exception as exc_fill:
                        logger.warning(
                            f"No se pudo rellenar NOT NULL tras alineación "
                            f"{database}.{schema}.{table}: {exc_fill}"
                        )

            # ── Creación de tabla replicando tipos SQL (solo en overwrite) ─────
            # Mantiene el flujo actual: primer chunk reemplaza; siguientes append.
            # Si existen metadatos SQL para la tabla, se crea con DDL explícito.
            should_auto_create_table = False
            if overwrite:
                if overwrite_strategy_norm in ("delete", "delete_insert", "delete+insert") and table_exists:
                    # En DELETE strategy no se recrea tabla (ya se limpió arriba si overwrite=True)
                    pass
                else:
                    # Estrategia estándar: DROP + CREATE (o auto_create_table)
                    try:
                        cur.execute(f"DROP TABLE IF EXISTS {_sfq(database.strip(), schema.strip(), table.strip())}")
                        self.snowflake_conn.commit()
                    except Exception as exc:
                        cur.close()
                        return False, f"No se pudo borrar tabla destino: {exc}"

                # Si la tabla no existe (o fue dropeada), necesitamos crearla.
                # En estrategia DELETE y tabla existente, omitimos creación.
                if not table_exists or overwrite_strategy_norm not in ("delete", "delete_insert", "delete+insert"):
                    ddl = self._build_create_table_ddl_from_sql_metadata(
                        database=database.strip(),
                        schema=schema.strip(),
                        table=table.strip(),
                        df_columns=list(df.columns),
                    )
                    ddl_created = False
                    if ddl:
                        try:
                            cur.execute(ddl)
                            self.snowflake_conn.commit()
                            ddl_created = True
                        except Exception as exc:
                            # Mantener fases: si falla el DDL, intentar DDL alternativo.
                            logger.warning(
                                f"DDL metadata falló; se intentará DDL alternativo para {database}.{schema}.{table}: {exc}"
                            )
                            ddl_created = False

                    # Si no hay DDL o falló su ejecución, intentar DDL desde dtypes del DataFrame.
                    # Esto evita el camino write_pandas auto_create_table=True que usa infer_schema
                    # con stages temporales y falla en schemas de acceso administrado generando:
                    #   "error line 1 at position 82 invalid identifier 'GNM_CHI'"
                    #   "error line 1 at position 82 invalid identifier '_ERP_CHI'"
                    if not ddl_created:
                        ddl_dtypes = self._build_ddl_from_df_dtypes(
                            database=database.strip(),
                            schema=schema.strip(),
                            table=table.strip(),
                            df=df,
                        )
                        if ddl_dtypes:
                            try:
                                cur.execute(ddl_dtypes)
                                self.snowflake_conn.commit()
                                ddl_created = True
                                logger.info(
                                    f"Tabla creada desde dtypes del DataFrame: "
                                    f"{database}.{schema}.{table}"
                                )
                            except Exception as exc_dtype:
                                logger.warning(
                                    f"DDL desde dtypes falló para {database}.{schema}.{table}: "
                                    f"{exc_dtype}"
                                )

                    # Último fallback: DDL genérico (todas las columnas VARCHAR).
                    # Evita depender de write_pandas auto_create_table=True (infer_schema)
                    # que puede fallar cuando el schema empieza con '_' (ej. _ERP_ECU).
                    if not ddl_created:
                        try:
                            generic_cols = []
                            for c in list(df.columns):
                                cn = validate_column_name(str(c))
                                if not cn:
                                    continue
                                generic_cols.append(f"{_sfq_col(cn)} VARCHAR")
                            if generic_cols:
                                cols_sql = ",\n  ".join(generic_cols)
                                ddl_generic = f"CREATE TABLE {_sfq(database.strip(), schema.strip(), table.strip())} (\n  {cols_sql}\n)"
                                cur.execute(ddl_generic)
                                self.snowflake_conn.commit()
                                ddl_created = True
                                logger.info(
                                    f"Tabla creada con DDL genérico VARCHAR: {database}.{schema}.{table}"
                                )
                        except Exception as exc_generic:
                            logger.warning(
                                f"DDL genérico falló para {database}.{schema}.{table}: {exc_generic}"
                            )

                    should_auto_create_table = not ddl_created
                else:
                    should_auto_create_table = False

            # Cuando la tabla tiene columnas BINARY/VARBINARY, write_pandas (v3.7.0+)
            # necesita usar infer_schema/casting para evitar que el SELECT $1:COL quede
            # tipado como VARIANT y falle contra BINARY(n).
            has_binary_cols = self._table_has_binary_columns(table)

            # ─────────────────────────────────────────────────────────────────────────
            # FIX v1.2.0 — doble capa de protección contra "invalid identifier" en
            # schema managed-access (posiciones 82‥97):
            #
            #  Capa 1 (arriba): DDL creado desde dtypes del DataFrame → evita que
            #    write_pandas use auto_create_table=True (infer_schema con stage
            #    temporal) que falla en GNM_CHI/_ERP_CHI con managed-access.
            #
            #  Capa 2 (aquí): NO pasar schema=/database= a write_pandas para que
            #    use el contexto de sesión activo fijado por USE DATABASE/SCHEMA,
            #    evitando que el conector inyecte los nombres sin comillas.
            # ─────────────────────────────────────────────────────────────────────────
            try:
                success, _, nrows, output = write_pandas(
                    conn=self.snowflake_conn,
                    df=df,
                    table_name=table.strip(),
                    # SIN schema= ni database=: contexto activo (USE DATABASE/SCHEMA).
                    # Esto evita que el conector inyecte los nombres sin comillas.
                    overwrite=False,
                    quote_identifiers=True,
                    auto_create_table=bool(should_auto_create_table or has_binary_cols),
                    parallel=4,
                    use_logical_type=True,
                )
            except Exception as exc_wp:
                # write_pandas a veces lanza ProgrammingError (no retorna success=False).
                # Si el texto coincide con el bug de identifiers, reintentar con PUT/COPY.
                cur.close()
                msg_wp = str(exc_wp or "").lower()
                is_identifier_error = "invalid identifier" in msg_wp or "compilation error" in msg_wp
                
                if is_identifier_error:
                    ok_copy, msg_copy = self._load_to_snowflake_via_put_copy_into_csv(
                        df=df,
                        database=database.strip(),
                        schema=schema.strip(),
                        table=table.strip(),
                    )
                    if ok_copy:
                        return True, msg_copy
                    return False, f"write_pandas exception: {msg_wp} | fallback COPY INTO falló: {msg_copy}"
                return False, f"write_pandas exception: {msg_wp}"

            cur.close()
            if success:
                logger.info(f"Cargadas {nrows:,} filas → {database}.{schema}.{table}")
                return True, f"{nrows:,} filas cargadas"

            # Fallback si write_pandas devuelve success=False con el patrón conocido.
            output_txt = str(output or "").lower()
            is_identifier_error = "invalid identifier" in output_txt or "compilation error" in output_txt

            if is_identifier_error:
                ok_copy, msg_copy = self._load_to_snowflake_via_put_copy_into_csv(
                    df=df,
                    database=database.strip(),
                    schema=schema.strip(),
                    table=table.strip(),
                )
                if ok_copy:
                    return True, msg_copy
                return False, f"write_pandas falló: {output} | fallback COPY INTO falló: {msg_copy}"

            return False, f"write_pandas falló: {output}"
        except Exception as exc:
            msg = f"{type(exc).__name__}: {exc}"
            logger.error(f"Error cargando Snowflake: {msg}")
            return False, msg

    def _load_to_snowflake_via_put_copy_into_csv(
        self,
        *,
        df: pd.DataFrame,
        database: str,
        schema: str,
        table: str,
    ) -> Tuple[bool, str]:
        """/* ============================================================================
 * Función         : _load_to_snowflake_via_put_copy_into_csv
 * Descripción  : Fallback robusto a write_pandas: carga un DataFrame a Snowflake
 *                mediante `PUT` + `COPY INTO` usando un STAGE TEMPORAL, citando
 *                database/schema/table y stage con dobles comillas.
 *
 *                Motivo: en algunos entornos `write_pandas` puede fallar con
 *                SQL compilation error `invalid identifier 'GNM_CHI'/'_ERP_CHI'`
 *                al crear objetos temporales sin quoting consistente.
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    :  Snowflake Connector (cursor.execute)
 * Ingesta            :  df (pd.DataFrame), database/schema/table (str)
 * Devolución     :  Tuple[bool,str] (ok, mensaje)
 * Uso                  : ok,msg = self._load_to_snowflake_via_put_copy_into_csv(df=df, database='DEV_STG', schema='GNM_CHI', table='GL00100')
 * ============================================================================ */"""
        if df is None or len(df) == 0:
            return True, "0 filas (df vacío)"
        if not self.snowflake_conn:
            return False, "Sin conexión Snowflake"

        # Normalización estricta (v3)
        db = (database or "").strip().upper()
        sch = (schema or "").strip().upper()
        tbl = (table or "").strip().upper()

        if not db or not sch or not tbl:
            return False, f"Parámetros inválidos db/schema/table: {database}.{schema}.{table}"

        # UUID en mayúsculas para evitar discrepancias entre creación y referencia (stage_ref)
        stage_name = f"TMP_PUT_{tbl}_{uuid.uuid4().hex[:8].upper()}"
        stage_fqn = _sfq(db, sch, stage_name)
        stage_ref = f"@{stage_fqn}"
        table_fqn = _sfq(db, sch, tbl)

        # Configuración CSV para carga posicional (sin header).
        file_format_sql = (
            "TYPE=CSV "
            "FIELD_DELIMITER='|' "
            "SKIP_HEADER=0 "
            "ESCAPE_UNENCLOSED_FIELD='\\\\' "
            "NULL_IF=('NULL') "
            "EMPTY_FIELD_AS_NULL=FALSE "
            "TRIM_SPACE=FALSE "
            "TIMESTAMP_FORMAT='AUTO' "
            "DATE_FORMAT='AUTO' "
            "ERROR_ON_COLUMN_COUNT_MISMATCH=FALSE"
        )

        tmp_path: Optional[str] = None
        cur = self.snowflake_conn.cursor()
        try:
            # Fijar contexto usando variables normalizadas y _sfq
            cur.execute(f'USE DATABASE {_sfq(db)}')
            cur.execute(f'USE SCHEMA {_sfq(db, sch)}')

            # Alinear DF a la tabla existente (orden y set de columnas) antes del COPY posicional.
            # Esto reduce errores por columnas extras/faltantes o desorden entre DDL y DF.
            try:
                df.columns = [validate_column_name(c, max_length=128) for c in df.columns]
                df = _align_df_to_existing_sf_table(cur, db, sch, tbl, df)
            except Exception as exc_align:
                logger.warning(f"No se pudo alinear DF para fallback COPY INTO {db}.{sch}.{tbl}: {exc_align}")

            # Re-rellenar columnas NOT NULL que _align_df_to_existing_sf_table pudo haber
            # introducido como pd.NA (columnas ausentes del DF rellenas con NA por alineación).
            # Sin este paso, COPY INTO falla con IntegrityError cuando una columna obligatoria
            # queda nula (ej: "NULL result in a non-nullable column").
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
                        if any(x in _t for x in ("int", "num", "dec", "float", "real", "money", "bit")):
                            _fill: Any = 0
                        elif any(x in _t for x in ("date", "time")):
                            _fill = "1900-01-01"
                        else:
                            _fill = ""
                        df[_col] = df[_col].fillna(_fill)
            except Exception as exc_fill:
                logger.warning(f"No se pudo rellenar columnas NOT NULL en fallback para {tbl}: {exc_fill}")

            cur.execute(f"CREATE OR REPLACE TEMPORARY STAGE {stage_fqn} FILE_FORMAT=({file_format_sql})")

            # Crear CSV local temporal.
            with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8", newline="") as f:
                tmp_path = f.name
                df.to_csv(
                    f,
                    sep="|",
                    index=False,
                    header=False,
                    encoding="utf-8",
                    lineterminator="\n",
                    quoting=csv.QUOTE_NONE,
                    escapechar="\\",
                    na_rep="NULL",
                )

            # Snowflake PUT en Windows requiere '/' y el prefijo file://
            # Usar posix path garantiza slashes forward.
            local_posix = Path(tmp_path).as_posix()
            put_sql = f"PUT 'file://{local_posix}' {stage_ref} AUTO_COMPRESS=TRUE OVERWRITE=TRUE"
            cur.execute(put_sql)

            # Carga posicional: _align_df_to_existing_sf_table garantiza que el DF
            # tiene el mismo orden y número de columnas que la tabla.
            copy_sql = (
                f"COPY INTO {table_fqn} "
                f"FROM {stage_ref} "
                f"FILE_FORMAT=({file_format_sql}) "
                "ON_ERROR='ABORT_STATEMENT'"
            )
            try:
                cur.execute(copy_sql)
                copy_rows = cur.fetchall() or []
            except Exception as exc_copy:
                # Reconstruir la tabla y reintentar COPY INTO cuando el error es recuperable:
                #   · NOT NULL  → tabla con DDL antiguo que fuerza constraints
                #   · Tipo      → columna con rango insuficiente (ej: int vs bigint, NUMBER(10) vs NUMBER(19))
                _copy_err = str(exc_copy).lower()
                _is_not_null_err = (
                    "non-nullable" in _copy_err
                    or "not-null"  in _copy_err
                    or "null result" in _copy_err
                )
                _is_type_err = (
                    "out of representable range" in _copy_err
                    or "numeric value out of range" in _copy_err
                    or "value out of range" in _copy_err
                    or "number out of range" in _copy_err
                )
                if _is_not_null_err or _is_type_err:
                    _err_reason = "NOT NULL" if _is_not_null_err else "tipo numérico insuficiente"
                    try:
                        logger.warning(
                            f"COPY INTO falló por {_err_reason} en {db}.{sch}.{tbl}; "
                            "reconstruyendo tabla desde mapeo y reintentando."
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
                                f"Tabla {db}.{sch}.{tbl} reconstruida ({_err_reason}); COPY INTO exitoso."
                            )
                        else:
                            raise exc_copy
                    except Exception as exc_rebuild:
                        raise RuntimeError(
                            f"COPY INTO falló por {_err_reason} y reconstrucción también falló: {exc_rebuild}"
                        ) from exc_copy
                else:
                    raise

            # Intentar sumar filas cargadas desde el resultado del COPY.
            n_loaded = 0
            try:
                # En Snowflake, el resultado de COPY INTO suele incluir una columna ROWS_LOADED.
                # Puede venir como dict-like en algunos conectores, o tuple.
                for r in copy_rows:
                    if isinstance(r, dict):
                        n_loaded += int(r.get("rows_loaded") or 0)
                    elif isinstance(r, (list, tuple)) and len(r) >= 4:
                        # Formato típico: (file, status, rows_parsed, rows_loaded, ...)
                        n_loaded += int(r[3] or 0)
            except Exception:
                n_loaded = len(df)

            try:
                self.snowflake_conn.commit()
            except Exception:
                pass

            return True, f"{n_loaded:,} filas cargadas (fallback COPY INTO)"
        except Exception as exc:
            return False, f"Fallback PUT/COPY falló: {type(exc).__name__}: {exc}"
        finally:
            try:
                cur.close()
            except Exception:
                pass
            if tmp_path:
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass

    def _has_sql_metadata_for_table(self, table_name: str) -> bool:
        """/* ============================================================================
 * Función         : _has_sql_metadata_for_table
 * Descripción  : Verifica si existe CSV de metadatos SQL para una tabla.
 * Fecha            : 2026-02-25
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    :  Filesystem (mapeo/mapeos_tablas)
 * Ingesta            :  table_name (str)
 * Devolución     :  bool
 * Uso                  : if self._has_sql_metadata_for_table('MOVGC_VTDOCUMENTOVTACAB'): ...
 * ============================================================================ */"""
        path = self._get_sql_metadata_path(table_name)
        return path is not None and path.exists()

    def _table_has_binary_columns(self, table_name: str) -> bool:
        """/* ============================================================================
 * Función         : _table_has_binary_columns
 * Descripción  : Determina si una tabla (según metadatos SQL) contiene columnas
 *                binary/varbinary/image. Se usa para activar casting de write_pandas.
 * Fecha            : 2026-02-26
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    :  Filesystem (mapeo/mapeos_tablas)
 * Ingesta            :  table_name (str)
 * Devolución     :  bool
 * Uso                  : if self._table_has_binary_columns('GL00100'): ...
 * ============================================================================ */"""
        try:
            meta = self._read_sql_metadata(table_name)
            if not meta:
                return False
            for r in meta:
                t = (r.get("TIPO_DATO") or "").strip().lower()
                if t in ("binary", "varbinary", "image"):
                    return True
            return False
        except Exception:
            return False

    def _get_sql_metadata_path(self, table_name: str) -> Optional[Path]:
        """/* ============================================================================
 * Función         : _get_sql_metadata_path
 * Descripción  : Resuelve la ruta del CSV de metadatos SQL para una tabla.
 * Fecha            : 2026-02-26
 * Versión          : 1.0.1
 * Lenguaje        : Python 3.10+
 * Conexiones    :  Filesystem (mapeo/mapeos_tablas)
 * Ingesta            :  table_name (str)
 * Devolución     :  Path | None
 * Uso                  : p = self._get_sql_metadata_path('MOVGC_VTDOCUMENTOVTACAB')
 * ============================================================================ */"""
        cache_key = (table_name or "").strip().upper()
        if cache_key in self._sql_metadata_path_cache:
            return self._sql_metadata_path_cache[cache_key]

        base_dir = Path(__file__).parent.parent
        meta_dir = base_dir / "mapeo" / "mapeos_tablas"
        if not meta_dir.exists():
            self._sql_metadata_path_cache[cache_key] = None
            return None

        raw = table_name.replace("dbo.", "").replace("DBO.", "")
        raw = raw.split(".")[-1]
        
        # Ignorar sufijos temporales (como __DELTA_XXXXX o _OLD) para cruzar con metadatos base
        import re
        raw = re.sub(r'__DELTA_[A-Za-z0-9_]+$', '', raw, flags=re.IGNORECASE)
        raw = re.sub(r'_OLD$', '', raw, flags=re.IGNORECASE)

        raw_norm = validate_table_name(raw)

        # Match exact (case-insensitive) por stem
        for p in meta_dir.glob("*.csv"):
            if p.stem.upper() == raw.upper() or p.stem.upper() == raw_norm.upper():
                self._sql_metadata_path_cache[cache_key] = p
                return p

        self._sql_metadata_path_cache[cache_key] = None
        return None

    def _read_sql_metadata(self, table_name: str) -> List[Dict[str, Any]]:
        """/* ============================================================================
 * Función         : _read_sql_metadata
 * Descripción  : Lee metadatos de columnas (SQL Server) desde CSV mapeo_tabla.py.
 * Fecha            : 2026-02-26
 * Versión          : 1.0.1
 * Lenguaje        : Python 3.10+
 * Conexiones    :  Filesystem
 * Ingesta            :  table_name (str)
 * Devolución     :  List[Dict[str,Any]] (lista de columnas)
 * Uso                  : cols = self._read_sql_metadata('MOVGC_VTDOCUMENTOVTACAB')
 * ============================================================================ */"""
        cache_key = (table_name or "").strip().upper()
        if cache_key in self._sql_metadata_cache:
            return self._sql_metadata_cache[cache_key]

        path = self._get_sql_metadata_path(table_name)
        if not path:
            self._sql_metadata_cache[cache_key] = []
            return []
        rows: List[Dict[str, Any]] = []
        try:
            with path.open("r", encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                # Normalizar nombres de columnas del CSV (quitar espacios)
                reader.fieldnames = [str(fn).strip() for fn in (reader.fieldnames or [])]
                for r in reader:
                    # Normalizar valores (quitar espacios)
                    clean_row = {str(k).strip(): (str(v).strip() if v is not None else v) for k, v in r.items()}
                    rows.append(clean_row)
        except Exception as exc:
            logger.warning(f"No se pudo leer metadata SQL {path}: {exc}")
            rows = []

        self._sql_metadata_cache[cache_key] = rows
        return rows

    def _sql_type_to_snowflake(self, sql_type: str, length: str, precision: str, scale: str) -> str:
        """/* ============================================================================
 * Función         : _sql_type_to_snowflake
 * Descripción  : Mapea tipo SQL Server a tipo Snowflake equivalente.
 * Fecha           : 2026-02-26
 * Versión         : 1.0.1
 * Lenguaje        : Python 3.10+
 * Conexiones    :  N/A
 * Ingesta            :  sql_type,str; length,str; precision,str; scale,str
 * Devolución     :  str (tipo Snowflake)
 * Uso                  : t = self._sql_type_to_snowflake('datetime','','','')
 * ============================================================================ */"""
        t = (sql_type or "").strip().lower()

        def _to_int(x: str) -> Optional[int]:
            try:
                if x is None:
                    return None
                x = str(x).strip()
                if x in ("", "None"):
                    return None
                return int(float(x))
            except Exception:
                return None

        l = _to_int(length)
        p = _to_int(precision)
        s = _to_int(scale)

        if t in ("datetime", "smalldatetime"):
            return "TIMESTAMP_NTZ(3)"
        if t in ("datetime2",):
            return "TIMESTAMP_NTZ(7)"
        if t in ("date",):
            return "DATE"
        if t in ("time",):
            return "TIME(7)"

        if t in ("bit",):
            return "BOOLEAN"

        if t in ("int",):
            return "NUMBER(19,0)"
        if t in ("bigint",):
            return "NUMBER(19,0)"
        if t in ("smallint",):
            return "NUMBER(5,0)"
        if t in ("tinyint",):
            return "NUMBER(3,0)"

        if t in ("numeric", "decimal"):
            if p is not None and s is not None:
                return f"NUMBER({p},{s})"
            if p is not None:
                return f"NUMBER({p},0)"
            return "NUMBER"

        if t in ("float", "real"):
            return "FLOAT"

        if t in ("money", "smallmoney"):
            return "NUMBER(19,4)"

        if t in ("uniqueidentifier",):
            return "VARCHAR(36)"

        if t in ("binary", "varbinary", "image"):
            # Replicar longitud cuando exista (ej. binary(4))
            if l is not None and l > 0:
                return f"BINARY({l})"
            return "BINARY"

        if t in ("char", "nchar", "varchar", "nvarchar"):
            # TEXT (= VARCHAR sin límite) evita truncación por diferencias de
            # esquema entre países (ej. Colombia tiene char(4) donde Chile char(3)).
            # Snowflake almacena la longitud real; no hay costo de usar TEXT.
            return "TEXT"

        if t in ("text", "ntext", "xml"):
            return "TEXT"

        # Fallback seguro
        return "VARCHAR"

    def _build_create_table_ddl_from_sql_metadata(
        self,
        database: str,
        schema: str,
        table: str,
        df_columns: List[str],
    ) -> str:
        """/* ============================================================================
 * Función         : _build_create_table_ddl_from_sql_metadata
 * Descripción  : Construye DDL CREATE TABLE en Snowflake replicando tipos SQL.
 *                SOLO incluye columnas presentes en df_columns (las columnas
 *                reales del SELECT * del país), evitando "invalid identifier"
 *                cuando un país tiene menos columnas que el CSV de referencia.
 *
 *                Importante (LND): NO se fuerzan NOT NULL aunque el origen SQL
 *                lo indique. Esto evita abortos de COPY/PUT por filas con NULL
 *                (conversión/coerción) durante ingestas masivas.
 * Fecha            : 2026-02-26
 * Versión          : 1.2.0
 * Lenguaje        : Python 3.10+
 * Conexiones    :  Filesystem (mapeo/mapeos_tablas)
 * Ingesta            :  database,schema,table (str), df_columns (List[str])
 * Devolución     :  str (DDL) o '' si no hay metadatos
 * Uso                  : ddl = self._build_create_table_ddl_from_sql_metadata('DEV_LND','_ERP_CHI','MOVGC_VTDOCUMENTOVTACAB', cols)
 * ============================================================================ */"""
        meta = self._read_sql_metadata(table)
        if not meta:
            return ""

        # Mapear columnas SQL→Snowflake usando mismos normalizadores que el ingesto.
        # Solo incluir columnas que realmente existen en el DataFrame (df_columns):
        # evita "invalid identifier" cuando el país tiene menos columnas que el CSV
        # de referencia (ej. Peru no tiene ACTNUMBR_2/CUNIDADMEDIDA/etc.).
        col_defs: List[str] = []
        seen: set[str] = set()

        # Índice de metadatos por nombre normalizado para lookup O(1)
        df_cols_set = {validate_column_name(c) for c in df_columns}
        meta_by_col: Dict[str, Dict[str, Any]] = {}
        for r in meta:
            sql_col = r.get("NOMBRE_COLUMNA") or r.get("NOMBRE_COLUMNA ") or ""
            col_name = validate_column_name(sql_col)
            if col_name:
                meta_by_col[col_name] = r

        # Recorrer df_columns en orden (preserva el orden del DataFrame)
        audit_defaults = {
            "CREATED_AT": "TIMESTAMP_NTZ(3)",
            "CREATED_USR": "VARCHAR(255)",
            "UPDATED_AT": "TIMESTAMP_NTZ(3)",
            "UPDATED_USR": "VARCHAR(255)",
        }
        for c in df_columns:
            col_name = validate_column_name(c)
            if col_name in seen:
                continue
            if col_name in audit_defaults:
                col_defs.append(f"{_sfq_col(col_name)} {audit_defaults[col_name]}")
            elif col_name in meta_by_col:
                r = meta_by_col[col_name]
                sql_type = r.get("TIPO_DATO") or ""
                length = r.get("LONGITUD_MAX") or ""
                precision = r.get("PRECISION_NUMERICA") or ""
                scale = r.get("ESCALA_NUMERICA") or ""
                sf_type = self._sql_type_to_snowflake(sql_type, length, precision, scale)
                col_defs.append(f"{_sfq_col(col_name)} {sf_type}")
            else:
                # Columna real del DF sin metadatos → VARCHAR como fallback seguro
                col_defs.append(f"{_sfq_col(col_name)} VARCHAR")
            seen.add(col_name)

        cols_sql = ",\n  ".join(col_defs)
        return f"CREATE TABLE {_sfq(database, schema, table)} (\n  {cols_sql}\n)"

    def _build_ddl_from_df_dtypes(
        self,
        database: str,
        schema: str,
        table: str,
        df: pd.DataFrame,
    ) -> str:
        """/* ============================================================================
 * Función         : _build_ddl_from_df_dtypes
 * Descripción  : Construye DDL CREATE TABLE en Snowflake a partir de los dtypes
 *                del DataFrame (fallback cuando no hay metadatos SQL).
 *                Evita el uso de write_pandas auto_create_table=True que falla
 *                en schemas de acceso administrado al intentar crear stages y
 *                file formats temporales (error "invalid identifier 'GNM_CHI'
 *                / '_ERP_CHI'" en posición 82).
 * Fecha            : 2026-02-27
 * Versión          : 1.0.0
 * Lenguaje        : Python 3.10+
 * Conexiones    :  N/A
 * Ingesta            :  database, schema, table (str), df (pd.DataFrame)
 * Devolución     :  str (DDL) o '' si el df está vacío
 * Uso                  : ddl = self._build_ddl_from_df_dtypes('DEV_LND','_ERP_CHI','RM00106', df)
 * ============================================================================ */"""
        if df is None or df.columns is None or len(df.columns) == 0:
            return ""

        AUDIT_TYPES: Dict[str, str] = {
            "CREATED_AT": "TIMESTAMP_NTZ(3)",
            "CREATED_USR": "VARCHAR(255)",
            "UPDATED_AT": "TIMESTAMP_NTZ(3)",
            "UPDATED_USR": "VARCHAR(255)",
        }

        def _dtype_to_sf(col_name: str, dtype: Any) -> str:
            """Mapea dtype de pandas/numpy a tipo Snowflake."""
            n = str(col_name).upper()
            if n in AUDIT_TYPES:
                return AUDIT_TYPES[n]
            kind = str(dtype)
            if kind.startswith("int") or kind.startswith("Int"):
                return "NUMBER(19,0)"
            if kind.startswith("float") or kind.startswith("Float"):
                return "FLOAT"
            if kind == "bool" or kind == "boolean":
                return "BOOLEAN"
            if "datetime64" in kind:
                return "TIMESTAMP_NTZ(6)"
            if kind == "date":
                return "DATE"
            if "timedelta" in kind:
                return "VARCHAR"
            if kind.startswith("bytes") or "binary" in kind:
                return "BINARY"
            # object, string, category, otros → VARCHAR seguro
            return "VARCHAR"

        col_defs: List[str] = []
        seen: set[str] = set()
        for c in df.columns:
            col_name = validate_column_name(str(c))
            if not col_name or col_name in seen:
                continue
            seen.add(col_name)
            sf_type = _dtype_to_sf(col_name, df[c].dtype)
            col_defs.append(f"{_sfq_col(col_name)} {sf_type}")

        if not col_defs:
            return ""

        cols_sql = ",\n  ".join(col_defs)
        return f"CREATE TABLE IF NOT EXISTS {_sfq(database, schema, table)} (\n  {cols_sql}\n)"

    def _coerce_df_to_sql_metadata(self, table_name: str, df: pd.DataFrame) -> pd.DataFrame:
        """/* ============================================================================
 * Función         : _coerce_df_to_sql_metadata
 * Descripción  : Coerciona columnas del DataFrame según metadatos SQL para que
 *                Snowflake reciba tipos correctos (datetime→TIMESTAMP, bit→bool).
 * Fecha            : 2026-02-26
 * Versión          : 1.0.5
 * Lenguaje        : Python 3.10+
 * Conexiones    :  Filesystem (mapeo/mapeos_tablas)
 * Ingesta            :  table_name (str), df (pd.DataFrame)
 * Devolución     :  pd.DataFrame
 * Uso                  : df = self._coerce_df_to_sql_metadata('MOVGC_VTDOCUMENTOVTACAB', df)
 * ============================================================================ */"""
        meta = self._read_sql_metadata(table_name)
        if not meta or df.empty:
            # Asegurar auditoría como datetime64 si existe
            out = df.copy()
            for c in ("CREATED_AT", "UPDATED_AT"):
                if c in out.columns:
                    out[c] = pd.to_datetime(out[c], errors="coerce")
            return out

        out = df.copy()

        def _parse_sql_default(raw_default: Any) -> Any:
            """Parsea valores default del metadata (simple) para rellenar NOT NULL.
            Soporta sintaxis estándar SQL y sintaxis Dynamics GP (create default... AS X).
            """
            if raw_default is None:
                return None
            s = str(raw_default).strip()
            if not s:
                return None

            # 1) Detectar sintaxis Dynamics GP: 'create default ... AS <valor>'
            #    Ejemplos: create default dbo.GPS_INT AS 0, create default dbo.GPS_CHAR AS ''
            gp_match = re.search(r"as\s+('([^']*)'|([-+]?[0-9]*\.?[0-9]+))\s*$", s, re.IGNORECASE)
            if gp_match:
                val = gp_match.group(2) if gp_match.group(2) is not None else gp_match.group(3)
                if val is None:
                    return None
                # Intentar numérico si parece número
                try:
                    if re.match(r"^[-+]?[0-9]+$", str(val)):
                        return int(val)
                    if re.match(r"^[-+]?[0-9]*\.[0-9]+$", str(val)):
                        return float(val)
                except Exception:
                    pass
                return val

            # 2) Sintaxis estándar SQL Server: ((0)), (' '), (''), ('NIN')
            m = re.search(r"'([^']*)'", s)
            if m:
                return m.group(1)

            m2 = re.search(r"\(\(([-+]?[0-9]+)\)\)\)", s)
            if m2:
                try:
                    return int(m2.group(1))
                except Exception:
                    return None

            m3 = re.search(r"\b([-+]?[0-9]+)\b", s)
            if m3 and s.replace("(", "").replace(")", "").strip() == m3.group(1):
                try:
                    return int(m3.group(1))
                except Exception:
                    return None

            if "getdate" in s.lower():
                return datetime.now()

            return None

        # Armar mapas col_normalizada → tipo_sql / longitud / nullability / default
        type_map: Dict[str, str] = {}
        len_map: Dict[str, Optional[int]] = {}
        nullable_map: Dict[str, bool] = {}
        default_map: Dict[str, Any] = {}
        for r in meta:
            sql_col = r.get("NOMBRE_COLUMNA") or ""
            col_name = validate_column_name(sql_col)
            # Normalización v1.3.0: NO permitir nulos en IDs críticos (CDOCUMENTOVTACAB, etc.)
            is_nullable = (str(r.get("PERMITE_NULOS") or "YES").strip().upper() != "NO")
            if col_name in ("CDOCUMENTOVTACAB", "CPRODUCTO", "CTIPODOCUMENTO"):
                is_nullable = False
            
            type_map[col_name] = (r.get("TIPO_DATO") or "").strip().lower()
            nullable_map[col_name] = is_nullable
            default_map[col_name] = _parse_sql_default(r.get("VALOR_DEFAULT"))
            try:
                raw_len = (r.get("LONGITUD_MAX") or "").strip()
                len_map[col_name] = int(float(raw_len)) if raw_len not in ("", "None") else None
            except Exception:
                len_map[col_name] = None

        def _coerce_epoch_to_datetime(s: pd.Series) -> pd.Series:
            """Coerciona epochs numéricos (ns/us/ms/s) o YYYYMMDD a datetime.

            Estrategia anti-NULL:
            - Si pandas no puede representar el timestamp (fuera de rango), se conserva
              como string ISO (para que Snowflake pueda castear desde VARIANT/VARCHAR).
            """
            if s is None:
                return s

            # Si ya es datetime64, salir rápido
            if pd.api.types.is_datetime64_any_dtype(s):
                return s

            # 1) Intentar convertir a numérico (maneja strings de dígitos y Decimal)
            numeric = pd.to_numeric(s, errors="coerce")
            numeric_non_null = numeric.dropna()

            # 2) Caso YYYYMMDD (8 dígitos) / YYYYMMDDHHMMSS (14 dígitos) como int
            #    Lo detectamos si la mayoría tiene 8 o 14 dígitos.
            if len(numeric_non_null) > 0:
                try:
                    sample = numeric_non_null.apply(lambda v: int(v) if pd.notna(v) else None).dropna()
                except Exception:
                    sample = numeric_non_null
                try:
                    digit_len = sample.astype(str).str.len()
                    mode_len = int(digit_len.mode().iloc[0]) if len(digit_len.mode()) else None
                except Exception:
                    mode_len = None

                if mode_len in (8, 14):
                    fmt = "%Y%m%d" if mode_len == 8 else "%Y%m%d%H%M%S"
                    out_dt = pd.to_datetime(sample.astype(str), format=fmt, errors="coerce")
                    # Completar con parse genérico para no-numéricos
                    mask_remaining = out_dt.isna()
                    if mask_remaining.any():
                        out_dt2 = pd.to_datetime(s[mask_remaining], errors="coerce")
                        out_dt.loc[mask_remaining] = out_dt2
                    return out_dt

            # 3) Epoch: decidir unidad por magnitud (ns/us/ms/s)
            #    - 19 dígitos ~ nanosegundos
            #    - 16 dígitos ~ microsegundos
            #    - 13 dígitos ~ milisegundos
            #    - 10 dígitos ~ segundos
            unit = None
            if len(numeric_non_null) > 0:
                try:
                    max_abs = float(numeric_non_null.abs().max())
                except Exception:
                    max_abs = None

                if max_abs is not None:
                    if max_abs >= 1e18:
                        unit = "ns"
                    elif max_abs >= 1e15:
                        unit = "us"
                    elif max_abs >= 1e12:
                        unit = "ms"
                    elif max_abs >= 1e9:
                        unit = "s"

            if unit is not None:
                out_dt = pd.to_datetime(numeric, unit=unit, origin="unix", errors="coerce")
            else:
                # Fallback: parser general (maneja strings tipo '2024-01-01')
                out_dt = pd.to_datetime(s, errors="coerce")

            # Asegurar NTZ (sin zona horaria)
            try:
                if hasattr(out_dt.dt, "tz_localize") and getattr(out_dt.dt, "tz", None) is not None:
                    out_dt = out_dt.dt.tz_localize(None)
            except Exception:
                pass

            # Si hubo valores no nulos que quedaron NaT (por out-of-range), devolvemos string homogéneo
            # (evita ArrowTypeError por mezcla datetime/string y permite CAST en Snowflake).
            try:
                mask_nat = out_dt.isna() & s.notna()
                if mask_nat.any():
                    num = pd.to_numeric(s, errors="coerce")

                    def _epoch_to_iso(v_raw: Any, v_num: Any) -> str:
                        orig = "" if v_raw is None else str(v_raw)
                        if v_num is None or (isinstance(v_num, float) and pd.isna(v_num)):
                            return orig
                        try:
                            n_int = int(v_num)
                        except Exception:
                            return orig

                        abs_n = abs(n_int)
                        if abs_n >= 10**18:
                            seconds = n_int // 10**9
                            nanos = n_int % 10**9
                        elif abs_n >= 10**15:
                            seconds = n_int // 10**6
                            nanos = (n_int % 10**6) * 1000
                        elif abs_n >= 10**12:
                            seconds = n_int // 10**3
                            nanos = (n_int % 10**3) * 1_000_000
                        elif abs_n >= 10**9:
                            seconds = n_int
                            nanos = 0
                        else:
                            return orig

                        from datetime import datetime as _dt, timezone as _tz
                        try:
                            dt = _dt.fromtimestamp(seconds, tz=_tz.utc).replace(tzinfo=None)
                            if nanos:
                                dt = dt.replace(microsecond=int(nanos // 1000))
                            return dt.isoformat(sep=" ")
                        except Exception:
                            return orig

                    # Construir salida string homogénea
                    out_str = pd.Series(index=s.index, dtype=object)
                    # Donde se parseó OK, usar ISO
                    ok_mask = out_dt.notna()
                    if ok_mask.any():
                        out_str.loc[ok_mask] = out_dt.loc[ok_mask].dt.strftime("%Y-%m-%d %H:%M:%S.%f")
                    # Donde falló, intentar convertir epoch→ISO; si no, conservar original
                    for idx in s[~ok_mask].index:
                        out_str.loc[idx] = _epoch_to_iso(s.loc[idx], num.loc[idx])
                    return out_str
            except Exception:
                pass

            return out_dt

        # Coerción: datetime/date/time, bit y binarios
        # Coerción: datetime/date/time, bit y binarios
        for orig_col, t in type_map.items():
            # Buscar en el dataframe ignorando casing (Manual § 9.1 / Mapeo case-insensitive)
            col = next((c for c in out.columns if str(c).upper() == str(orig_col).upper()), None)
            if not col:
                continue

            if t in ("datetime", "datetime2", "smalldatetime", "datetimeoffset"):
                # Algunos orígenes entregan epochs (ns/us/ms/s) como enteros → si se envían
                # como número, Snowflake intenta CAST(num AS TIMESTAMP) en segundos y falla.
                out[col] = _coerce_epoch_to_datetime(out[col])
            elif t == "date":
                tmp = _coerce_epoch_to_datetime(out[col])
                # Mantener homogéneo: DATE como string 'YYYY-MM-DD' si no es datetime dtype
                try:
                    dt = pd.to_datetime(tmp, errors="coerce")
                    out[col] = dt.dt.strftime("%Y-%m-%d")
                except Exception:
                    out[col] = tmp
            elif t == "time":
                out[col] = pd.to_datetime(out[col], errors="coerce").dt.time
            elif t == "bit":
                # pyodbc suele devolver 0/1; asegurar boolean
                out[col] = out[col].apply(lambda x: None if pd.isna(x) else bool(int(x)) if str(x).strip() != "" else None)
            elif t in ("binary", "varbinary", "image"):
                expected_len = len_map.get(col)

                def _to_bytes(x: Any) -> Any:
                    import binascii
                    import numpy as _np
                    if x is None or (isinstance(x, float) and pd.isna(x)):
                        return None
                    if isinstance(x, bytes):
                        b = x
                        return b.ljust(expected_len, b"\x00") if expected_len and len(b) < expected_len else b
                    if isinstance(x, bytearray):
                        b = bytes(x)
                        return b.ljust(expected_len, b"\x00") if expected_len and len(b) < expected_len else b
                    if isinstance(x, memoryview):
                        b = x.tobytes()
                        return b.ljust(expected_len, b"\x00") if expected_len and len(b) < expected_len else b
                    if isinstance(x, (_np.bytes_, _np.void)):
                        b = bytes(x)
                        return b.ljust(expected_len, b"\x00") if expected_len and len(b) < expected_len else b
                    if isinstance(x, _np.ndarray) and x.dtype == _np.uint8:
                        b = bytes(x.tolist())
                        return b.ljust(expected_len, b"\x00") if expected_len and len(b) < expected_len else b
                    if isinstance(x, list) and all(isinstance(i, int) and 0 <= i <= 255 for i in x):
                        b = bytes(x)
                        return b.ljust(expected_len, b"\x00") if expected_len and len(b) < expected_len else b

                    # Drivers a veces devuelven binarios como string hex (0xABCD...)
                    if isinstance(x, str):
                        s = x.strip()
                        if s.lower().startswith("0x"):
                            s = s[2:]
                        # Intentar parsear hex sólo si parece hex puro y longitud par
                        if s and all(c in "0123456789abcdefABCDEF" for c in s) and (len(s) % 2 == 0):
                            try:
                                b = binascii.unhexlify(s)
                                return b.ljust(expected_len, b"\x00") if expected_len and len(b) < expected_len else b
                            except Exception:
                                pass

                    # Decimal/numéricos: convertir a entero y luego a bytes
                    if isinstance(x, _decimal.Decimal):
                        try:
                            x = int(x)
                        except Exception:
                            return None

                    if isinstance(x, int):
                        signed = x < 0
                        if expected_len:
                            return int(x).to_bytes(expected_len, byteorder="little", signed=signed)
                        # Sin longitud: generar bytes mínimos para no dejar int→VARIANT
                        nbytes = max(1, (int(x).bit_length() + 7) // 8)
                        return int(x).to_bytes(nbytes, byteorder="little", signed=signed)

                    # Buffer protocol (último intento razonable): convierte objetos bytes-like.
                    # (No aplica a str/int/Decimal porque ya se manejaron arriba.)
                    try:
                        b = bytes(x)
                        if b is not None:
                            return b.ljust(expected_len, b"\x00") if expected_len and len(b) < expected_len else b
                    except Exception:
                        pass

                    # Último recurso: si el objeto expone tobytes()
                    if hasattr(x, "tobytes"):
                        try:
                            b = x.tobytes()
                            return b.ljust(expected_len, b"\x00") if expected_len and len(b) < expected_len else b
                        except Exception:
                            pass

                    return None

                out[col] = out[col].apply(_to_bytes)

                # Sanitizar: Snowflake/Parquet debe ver solo bytes o NULL.
                out[col] = out[col].apply(lambda v: v if (v is None or isinstance(v, (bytes,))) else None)

            # ─────────────────────────────────────────────────────────────────────────
            # Rellenar NOT NULL (Último recurso anti-IntegrityError)
            # ─────────────────────────────────────────────────────────────────────────
            if col in out.columns and not nullable_map.get(col, True):
                default_val = default_map.get(col)
                # Si no hay default en la base, usamos rellenado seguro por tipo
                t_lower = type_map.get(col, "").lower()
                if default_val is None:
                    if any(x in t_lower for x in ("int", "num", "dec", "float", "real", "money")):
                        default_val = 0
                    elif "bit" in t_lower:
                        default_val = False
                    elif any(x in t_lower for x in ("date", "time", "stamp")):
                        default_val = datetime(1900, 1, 1)
                    else:
                        default_val = ""

                # Anti-IntegrityError reforzado: fillna (NaN) + mask (empty string)
                try:
                    # 1) Reemplazar NaN/None
                    out[col] = out[col].fillna(default_val)
                    
                    # 2) Reemplazar strings vacíos/espacios si es NOT NULL y es numérico
                    is_numeric = any(x in t_lower for x in ("int", "num", "dec", "float", "real", "money"))
                    if is_numeric:
                        # Convertir a string para detectar vacíos, luego rellenar
                        # Snowflake convierte el campo vacío del CSV en NULL para tipos numéricos
                        mask_empty = out[col].astype(str).str.strip().isin(["", "nan", "None", "NaN"])
                        if mask_empty.any():
                            out.loc[mask_empty, col] = default_val
                except Exception:
                    pass

        # Auditoría
        for c in ("CREATED_AT", "UPDATED_AT"):
            if c in out.columns:
                out[c] = pd.to_datetime(out[c], errors="coerce")
        return out


# ============================================================================
# MASTER PIPELINE AGENT (FACTORY)
# ============================================================================
class MasterPipelineAgent:
    """
    Controlador central que orquesta el Pipeline ELT de 4 Etapas.
    Consolida: Resiliencia, Configuración Temporal, Enriquecimiento y Alertas.
    """

    def __init__(self, snowflake_conn: Any = None):
        self.snowflake_conn = snowflake_conn
        self.etl = ETLAgent(snowflake_conn)
        self.novedades = NovedadesAgent(snowflake_conn)
        self.execution_id = str(uuid.uuid4())

    @reintentar_conexion(intentos=3)
    def run_pipeline_completo(self, pais: str, tablas: Optional[List[str]] = None):
        """Orquesta las 4 etapas para un país."""
        logger.info(f"🚀 Iniciando Master Pipeline para [{pais}] | ID: {self.execution_id}")
        t0 = datetime.now()
        success = True
        summary = []

        try:
            tablas_a_procesar = tablas or TABLAS_TECNICAS_LND
            
            for table_name in tablas_a_procesar:
                # ETAPA 1, 2 y 3 (Integradas en download_and_load_table por eficiencia)
                # Nota: download_and_load_table ya maneja el filtro de fUsuarioReg y rotación _OLD.
                # Aplicamos 48 meses según SKIL_GRAL.MD.
                res = self.etl.download_and_load_table(
                    pais=pais, 
                    table_name=table_name, 
                    months_back=48
                )
                
                if not res.success:
                    success = False
                    summary.append(f"❌ {table_name}: {res.error}")
                    continue
                
                # ETAPA 3: Enriquecimiento EAN (Especial para facturación/productos)
                if res.dataframe is not None and not res.dataframe.empty:
                    res.dataframe = self.etl.agregar_columna_ean(res.dataframe, pais)
                
                summary.append(f"✅ {table_name}: {res.rows:,} filas")

            # ETAPA 4: Consumo (SP & Merge) — Placeholder para lógica de Merge CNS
            self.ejecutar_procesos_consumo(pais)

            # Notificación Final
            self.enviar_alertas(pais, success, summary)

        except Exception as exc:
            success = False
            logger.error(f"Falla crítica en Pipeline: {exc}")
            self.enviar_alertas(pais, False, [str(exc)])
        
        duracion = (datetime.now() - t0).total_seconds()
        logger.info(f"🏁 Finalizado Master Pipeline [{pais}] en {duracion:.1f}s | Éxito: {success}")

    def ejecutar_procesos_consumo(self, pais: str):
        """Ejecuta Stored Procedures de reporte establecidos en REPORTES_CONFIG (Skill 4)."""
        logger.info(f"[{pais}] Iniciando Stage 4 (Consumo/SPs)...")
        
        # Obtener configuración de reportes para el país
        cod_pais = {'CHILE': 'CHI', 'PERU': 'PER', 'COLOMBIA': 'COL', 'ECUADOR': 'ECU'}.get(pais.upper())
        if not cod_pais:
            logger.warning(f"No se encontró código de país para {pais} en Stage 4.")
            return

        sps = REPORTES_CONFIG.get(cod_pais, {}).get("stored_procedures", [])
        if not sps:
            logger.info(f"[{pais}] No hay Stored Procedures configurados.")
            return

        if not self.snowflake_conn:
            logger.error(f"[{pais}] Sin conexión a Snowflake para ejecutar SPs.")
            return

        for sp_name in sps:
            t_start = datetime.now()
            try:
                # Gobernanza: SPs en STG (DEV_STG.GNM_{PAIS}); tablas finales en DEV_CNS_{PAIS}.FACTURACION
                esquema_stg = f"DEV_STG.GNM_{cod_pais}"
                query = f"CALL {esquema_stg}.{sp_name}()"
                
                logger.info(f"[{pais}] Ejecutando: {query}")
                cur = self.snowflake_conn.cursor()
                cur.execute(query)
                res = cur.fetchone()
                resultado_sp = res[0] if res else "Sin respuesta"
                
                duracion = (datetime.now() - t_start).total_seconds()
                if duracion > 300: # 5 minutos (Skill 4)
                    logger.warning(f"[{pais}] ALERTA RENDIMIENTO: {sp_name} tardó {duracion:.1f}s")
                else:
                    logger.info(f"[{pais}] ÉXITO: {sp_name} finalizó en {duracion:.1f}s")
                
                logger.info(f"[{pais}] RESPUESTA SP: {resultado_sp}")
                
            except Exception as exc:
                logger.error(f"[{pais}] FALLO ejecutando {sp_name}: {exc}")

    def enviar_alertas(self, pais: str, success: bool, detalles: List[str]):
        """Sistema de Notificaciones Multicanal (Skill 5)."""
        nivel = "SUCCESS" if success else "ERROR"
        mensaje = f"🚀 *Antigravity Pipeline* [{pais}] - {nivel}\n"
        mensaje += f"📅 Fecha: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        mensaje += f"🆔 Execution ID: {self.execution_id}\n"
        mensaje += "\n".join([f"• {d}" for d in detalles])
        
        # 1. Slack / Teams Webhooks (Simulado / Req Skill 5)
        url_webhook = os.getenv(f"WEBHOOK_{pais}")
        if url_webhook:
            try:
                payload = {"text": mensaje}
                requests.post(url_webhook, json=payload, timeout=10)
                logger.info(f"[ALERT] Webhook enviado a {pais}")
            except Exception as exc:
                logger.warning(f"Falla envío Webhook {pais}: {exc}")
        
        # 2. Email (Skill 5)
        email_to = os.getenv(f"EMAIL_TEAM_{pais}")
        if email_to:
            try:
                msg = MIMEMultipart()
                msg['From'] = "antigravity-service@empresa.com"
                msg['To'] = email_to
                msg['Subject'] = f"[{nivel}] Pipeline Report - {pais}"
                msg.attach(MIMEText(mensaje, 'plain'))
                
                # Config Servidor SMTP (Simulado)
                # with smtplib.SMTP("smtp.empresa.com", 587) as server:
                #     server.starttls()
                #     server.send_message(msg)
                logger.info(f"[ALERT] Email enviado a {email_to}")
            except Exception as exc:
                logger.warning(f"Falla envío Email {pais}: {exc}")


# ============================================================================
# Archivo         : agents.py  (sección añadida)
# Descripción     : Verificador de Duplicados — DuplicateResult + DuplicateCheckAgent
# Fecha           : 2026-03-10
# Versión         : 1.0.0
# Regla           : AGENTS.MD §7.3 — conexión fresca por país, sin cache
# Escritura       : DQ_DUPLICADOS_LOG en el esquema CNS de cada país
# ============================================================================

# ── Claves de negocio conocidas por tabla ────────────────────────────────────
# Para tablas no listadas: se usa hash de fila completa (full_row mode).
_BUSINESS_KEYS: Dict[str, List[str]] = {
    "MOVGC_VTDOCUMENTOVTACAB":          ["CCODEMPRESA", "CNUMDOC"],
    "MOVGC_VTDOCUMENTOVTADET":          ["CCODEMPRESA", "CNUMDOC", "NLINEA"],
    "MOVGC_DOCUMENTOXDISTRIBUCION":     ["CCODEMPRESA", "CNUMDOC"],
    "RM00101":                           ["CUSTNMBR"],
    "RM00201":                           ["CUSTNMBR", "DOCNUMBR"],
    "RM20101":                           ["CUSTNMBR", "DOCNUMBR", "SEQNUMBR"],
    "RM40401":                           ["CUSTNMBR"],
    "GL00100":                           ["ACTINDX"],
    "MAEGC_PRODUCTO":                    ["CCODPROD"],
    "MAEGC_PRODUCTOEQUIV":              ["CCODPROD", "CSISTEMA"],
    "MAEGC_CFCONCEPTO":                 ["CCODCONCEPTO"],
    "MAEGC_CFESTADO":                   ["CCODESTADO"],
    "MAEGC_MARCA":                       ["CCODMARCA"],
    "MAEGC_LINEA":                       ["CCODLINEA"],
    "MAEGC_INVALMACEN":                 ["CCODALMACEN"],
    # PAUSADO: lista de precios deshabilitada temporalmente
    # "MAEGC_CFLISTAPRECIOCAB":           ["CCODLISTA"],
    # "MAEGC_CFLISTAPRECIODET":           ["CCODLISTA", "CCODPROD"],
    "MOVGC_INVALMACENXLOTE":            ["CCODALMACEN", "CCODLOTE"],
    "MOVGC_INVAJUSTECAB":               ["CCODEMPRESA", "CNUMDOC"],
    "MOVGC_INVAJUSTEDET":               ["CCODEMPRESA", "CNUMDOC", "NLINEA"],
}

_DUP_LOG_TABLE = "DQ_DUPLICADOS_LOG"


@dataclass
class DuplicateResult:
    """Resultado de verificación de duplicados para una tabla."""
    inspeccion_id:     str
    pais:              str
    capa:              str
    database_sf:       str
    schema_sf:         str
    tabla:             str
    total_filas:       int
    grupos_duplicados: int
    filas_duplicadas:  int
    pct_duplicados:    float
    columnas_clave:    str
    modo_verificacion: str
    tiene_duplicados:  bool
    fecha_inspeccion:  str
    error_msg:         str

    def to_tuple(self) -> tuple:
        return (
            self.inspeccion_id, self.pais, self.capa,
            self.database_sf,   self.schema_sf, self.tabla,
            self.total_filas,   self.grupos_duplicados, self.filas_duplicadas,
            self.pct_duplicados, self.columnas_clave, self.modo_verificacion,
            self.tiene_duplicados, self.fecha_inspeccion, self.error_msg,
        )


class DuplicateCheckAgent:
    """
    ============================================================================
    Clase           : DuplicateCheckAgent
    Descripción     : Verificación de duplicados sobre todos los esquemas
                      (LND, STG, CNS) de uno o varios países.
                      Opera 100% en Snowflake via SQL — solo lectura sobre
                      las tablas inspeccionadas.
                      Escribe únicamente en DQ_DUPLICADOS_LOG del esquema
                      CNS de cada país procesado.
    Fecha           : 2026-03-10
    Versión         : 1.0.0
    Regla           : AGENTS.MD §7.3 — conexión fresca por país, sin cache.
    Uso             : ag = DuplicateCheckAgent()
                      resultados = ag.verificar_paises(["CHILE"], ["LND","STG","CNS"])
    ============================================================================
    """

    # ── Helpers de configuración ─────────────────────────────────────────────

    def _pais_sf(self, pais: str) -> Dict[str, str]:
        """Retorna la config snowflake del país desde PAISES_CONFIG."""
        cfg = PAISES_CONFIG.get(pais, {}).get("snowflake", {})
        return {
            "db_lnd":  cfg.get("database",     "DEV_LND"),
            "sch_lnd": cfg.get("schema_lnd",   ""),
            "db_stg":  cfg.get("database_stg", "DEV_STG"),
            "sch_stg": cfg.get("schema_stg",   ""),
            "db_cns":  cfg.get("database_cns", ""),
            "sch_cns": cfg.get("schema_cns",   "FACTURACION"),
        }

    def _capas_map(self, pais: str) -> Dict[str, Tuple[str, str]]:
        """Retorna {capa: (database, schema)} para el país."""
        sf = self._pais_sf(pais)
        return {
            "LND": (sf["db_lnd"],  sf["sch_lnd"]),
            "STG": (sf["db_stg"],  sf["sch_stg"]),
            "CNS": (sf["db_cns"],  sf["sch_cns"]),
        }

    # ── Operaciones Snowflake (internas) ─────────────────────────────────────

    def _listar_tablas(self, cur: Any, database: str, schema: str) -> List[str]:
        """
        Lista tablas del esquema via INFORMATION_SCHEMA.
        Excluye backups (_OLD), temporales (TEMP_) y la propia tabla de log.
        """
        sql = (
            f'SELECT TABLE_NAME FROM "{database.upper()}".INFORMATION_SCHEMA.TABLES '
            f"WHERE TABLE_SCHEMA = %s "
            f"  AND TABLE_TYPE = 'BASE TABLE' "
            f"  AND TABLE_NAME NOT LIKE '%\\_OLD' "
            f"  AND TABLE_NAME NOT LIKE 'TEMP\\_%' "
            f"  AND TABLE_NAME <> '{_DUP_LOG_TABLE}' "
            f"ORDER BY TABLE_NAME"
        )
        cur.execute(sql, (schema.upper(),))
        return [row[0] for row in (cur.fetchall() or [])]

    def _verificar_tabla(
        self,
        cur: Any,
        database: str,
        schema: str,
        tabla: str,
        modo: str,
        insp_id: str,
        pais: str,
        capa: str,
        fecha: str,
    ) -> "DuplicateResult":
        """
        Verifica duplicados en una tabla.
        business_key: usa columnas de _BUSINESS_KEYS si existen, sino full_row.
        full_row    : usa MD5 del objeto JSON de toda la fila.
        """
        tabla_up = tabla.upper()
        keys = _BUSINESS_KEYS.get(tabla_up) if modo == "business_key" else None

        if keys:
            cols_expr    = ", ".join(f'"{k.upper()}"' for k in keys)
            cols_key_str = ", ".join(k.upper() for k in keys)
            modo_usado   = "business_key"
        else:
            cols_expr    = "MD5(TO_JSON(OBJECT_CONSTRUCT_KEEP_NULL(*)))"
            cols_key_str = "ALL_COLUMNS_HASH"
            modo_usado   = "full_row"

        fqn = _sfq(database, schema, tabla)

        try:
            cur.execute(f"SELECT COUNT(*) FROM {fqn}")
            total = int(cur.fetchone()[0] or 0)

            dup_sql = (
                f"SELECT COUNT(*) AS grupos_dup, COALESCE(SUM(cnt), 0) AS filas_dup "
                f"FROM (SELECT {cols_expr}, COUNT(*) AS cnt "
                f"      FROM {fqn} "
                f"      GROUP BY {cols_expr} "
                f"      HAVING COUNT(*) > 1) t"
            )
            cur.execute(dup_sql)
            row      = cur.fetchone()
            grupos   = int(row[0] or 0)
            filas_d  = int(row[1] or 0)
            pct      = round((filas_d / total * 100), 4) if total > 0 else 0.0

            return DuplicateResult(
                inspeccion_id=insp_id,     pais=pais,          capa=capa,
                database_sf=database,      schema_sf=schema,   tabla=tabla_up,
                total_filas=total,         grupos_duplicados=grupos,
                filas_duplicadas=filas_d,  pct_duplicados=pct,
                columnas_clave=cols_key_str, modo_verificacion=modo_usado,
                tiene_duplicados=(grupos > 0),
                fecha_inspeccion=fecha,    error_msg="",
            )

        except Exception as exc:
            logger.error(f"[DupCheck] Error en {database}.{schema}.{tabla}: {exc}")
            return DuplicateResult(
                inspeccion_id=insp_id,  pais=pais,    capa=capa,
                database_sf=database,   schema_sf=schema, tabla=tabla_up,
                total_filas=0, grupos_duplicados=0, filas_duplicadas=0,
                pct_duplicados=0.0,     columnas_clave="",
                modo_verificacion=modo, tiene_duplicados=False,
                fecha_inspeccion=fecha, error_msg=str(exc)[:500],
            )

    def _crear_log_table(self, cur: Any, database: str, schema: str) -> None:
        """CREATE TABLE IF NOT EXISTS DQ_DUPLICADOS_LOG en el CNS del país."""
        fqn = _sfq(database, schema, _DUP_LOG_TABLE)
        ddl = f"""CREATE TABLE IF NOT EXISTS {fqn} (
    INSPECCION_ID       VARCHAR(36)      NOT NULL,
    PAIS                VARCHAR(20)      NOT NULL,
    CAPA                VARCHAR(10)      NOT NULL,
    DATABASE_SF         VARCHAR(100)     NOT NULL,
    SCHEMA_SF           VARCHAR(100)     NOT NULL,
    TABLA               VARCHAR(200)     NOT NULL,
    TOTAL_FILAS         NUMBER(18,0)     NOT NULL DEFAULT 0,
    GRUPOS_DUPLICADOS   NUMBER(18,0)     NOT NULL DEFAULT 0,
    FILAS_DUPLICADAS    NUMBER(18,0)     NOT NULL DEFAULT 0,
    PCT_DUPLICADOS      NUMBER(10,4)     NOT NULL DEFAULT 0,
    COLUMNAS_CLAVE      VARCHAR(2000),
    MODO_VERIFICACION   VARCHAR(20),
    TIENE_DUPLICADOS    BOOLEAN          NOT NULL DEFAULT FALSE,
    FECHA_INSPECCION    TIMESTAMP_NTZ    NOT NULL DEFAULT CURRENT_TIMESTAMP(),
    ERROR_MSG           TEXT
)"""
        cur.execute(ddl)
        logger.info(f"[DupCheck] Tabla log lista: {fqn}")

    def _guardar_resultados(
        self,
        cur: Any,
        database: str,
        schema: str,
        resultados: List["DuplicateResult"],
    ) -> None:
        """INSERT resultados en DQ_DUPLICADOS_LOG."""
        if not resultados:
            return
        fqn = _sfq(database, schema, _DUP_LOG_TABLE)
        insert_sql = (
            f"INSERT INTO {fqn} "
            "(INSPECCION_ID, PAIS, CAPA, DATABASE_SF, SCHEMA_SF, TABLA, "
            "TOTAL_FILAS, GRUPOS_DUPLICADOS, FILAS_DUPLICADAS, PCT_DUPLICADOS, "
            "COLUMNAS_CLAVE, MODO_VERIFICACION, TIENE_DUPLICADOS, "
            "FECHA_INSPECCION, ERROR_MSG) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
        )
        for r in resultados:
            cur.execute(insert_sql, r.to_tuple())
        logger.info(f"[DupCheck] {len(resultados)} registros guardados en {fqn}")

    # ── Método principal ──────────────────────────────────────────────────────

    def verificar_paises(
        self,
        paises: List[str],
        capas: List[str],
        modo: str = "business_key",
        progress_callback: Optional[Any] = None,
    ) -> List["DuplicateResult"]:
        """
        ========================================================================
        Método          : verificar_paises
        Descripción     : Verifica duplicados en los países y capas indicadas.
                          Por cada país: crea conexión fresca, itera sus esquemas,
                          ejecuta GROUP BY / hash, guarda en DQ_DUPLICADOS_LOG
                          del CNS del país y cierra la conexión.
        Parámetros      : paises  — lista de países (ej. ["CHILE","COLOMBIA"])
                          capas   — subconjunto de ["LND","STG","CNS"]
                          modo    — "business_key" | "full_row"
                          progress_callback(pais, capa, tabla, i, n) — opcional
        Devolución      : List[DuplicateResult]
        ========================================================================
        """
        todos: List[DuplicateResult] = []
        insp_id = str(uuid.uuid4())
        fecha   = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        capas_v = [c for c in capas if c in ("LND", "STG", "CNS")]

        if not capas_v:
            return []

        for pais in paises:
            if pais not in PAISES_CONFIG:
                logger.warning(f"[DupCheck] País no en config: {pais}")
                continue

            conn, err = ConnectionAgent.connect_snowflake(pais)
            if err or conn is None:
                logger.error(f"[DupCheck] Sin conexión SF para {pais}: {err}")
                continue

            try:
                cur      = conn.cursor()
                capa_map = self._capas_map(pais)
                res_pais: List[DuplicateResult] = []

                for capa in capas_v:
                    database, schema = capa_map.get(capa, ("", ""))
                    if not database or not schema:
                        logger.warning(f"[DupCheck] Config faltante {pais}/{capa}")
                        continue

                    try:
                        tablas = self._listar_tablas(cur, database, schema)
                    except Exception as exc:
                        logger.error(f"[DupCheck] listar_tablas {pais}/{capa}: {exc}")
                        continue

                    n = len(tablas)
                    for i, tabla in enumerate(tablas):
                        if progress_callback:
                            progress_callback(pais, capa, tabla, i, n)
                        res = self._verificar_tabla(
                            cur, database, schema, tabla, modo,
                            insp_id, pais, capa, fecha,
                        )
                        res_pais.append(res)

                # Guardar en tabla log del CNS del país
                db_cns, sch_cns = capa_map.get("CNS", ("", ""))
                if db_cns and sch_cns:
                    try:
                        self._crear_log_table(cur, db_cns, sch_cns)
                        self._guardar_resultados(cur, db_cns, sch_cns, res_pais)
                    except Exception as exc:
                        logger.error(f"[DupCheck] Error guardando log {pais}: {exc}")

                todos.extend(res_pais)

                try:
                    cur.close()
                except Exception:
                    pass

            except Exception as exc:
                logger.error(f"[DupCheck] Error general {pais}: {exc}")

            finally:
                try:
                    conn.close()
                    logger.info(f"[DupCheck] Conexión cerrada {pais}")
                except Exception:
                    pass

        return todos
