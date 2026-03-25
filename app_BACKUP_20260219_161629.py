# ============================================================================
# Archivo         : app.py
# Descripción     : Snowflake Data Factory - ETL Completo LND → STG → CNS
#                   con interfaz profesional Streamlit, normalización FASE 2,
#                   auditoría de novedades y diagnóstico multi-país
# Autor           : Oscar Fontana
# Fecha           : 2026-02-19
# Versión         : 8.0.0-PROFESSIONAL
# Lenguaje        : Python 3.10+
# Uso             : streamlit run app.py
# ============================================================================
"""
╔══════════════════════════════════════════════════════════════════════════╗
║  SNOWFLAKE DATA FACTORY                                                  ║
║  Versión: 8.0.0-PROFESSIONAL                                             ║
║  Estado: PRODUCCIÓN - CONEXIÓN LOCAL VÍA VPN                             ║
╠══════════════════════════════════════════════════════════════════════════╣
║  MEJORAS v8.0.0 respecto a v7.5.0                                        ║
├──────────────────────────────────────────────────────────────────────────┤
║  ✓ Conexión Snowflake via st.session_state (singleton, sin reconexión)   ║
║  ✓ UI profesional: Space Grotesk, paleta azul/cyan, animaciones CSS       ║
║  ✓ get_snowflake_db_schema unificado (LND/STG/CNS correctos)             ║
║  ✓ Export CSV / Parquet integrado en UI para reportes y tablas           ║
║  ✓ DQAgent mejorado: min, max, std, cardinalidad                         ║
║  ✓ Tab Diagnóstico: verificación schemas/permisos multi-país             ║
║  ✓ Context managers para conexiones SQL Server (sin memory leaks)        ║
║  ✓ chunk_size=10000, timeout=600s, log cada 50K filas                   ║
║  ✓ Cabeceras AGENTS.MD en script y todas las funciones                  ║
║  ✓ REPORTES_CONFIG con cns_table (Req. B / v7.5)                       ║
╚══════════════════════════════════════════════════════════════════════════╝
"""
from __future__ import annotations

import os
import sys
import json
import uuid
import hashlib
import re
import unicodedata
import subprocess
from contextlib import contextmanager
from datetime import datetime, timedelta, date
from typing import Optional, Dict, List, Tuple, Any, Generator
from dataclasses import dataclass, asdict
from pathlib import Path

import streamlit as st
import pandas as pd
import logging

from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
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
# IMPORTACIÓN LAZY DE DEPENDENCIAS OPCIONALES
# ============================================================================
try:
    import snowflake.connector
    from snowflake.connector.pandas_tools import write_pandas
    SNOWFLAKE_AVAILABLE = True
except ImportError:
    snowflake = None          # type: ignore[assignment]
    write_pandas = None       # type: ignore[assignment]
    SNOWFLAKE_AVAILABLE = False
    logger.warning("snowflake-connector-python no instalado")

try:
    import pymssql
    PYMSSQL_AVAILABLE = True
except ImportError:
    pymssql = None            # type: ignore[assignment]
    PYMSSQL_AVAILABLE = False
    logger.warning("pymssql no instalado")

try:
    import pyodbc
    PYODBC_AVAILABLE = True
except ImportError:
    pyodbc = None             # type: ignore[assignment]
    PYODBC_AVAILABLE = False
    logger.warning("pyodbc no instalado")

try:
    from snowflake.snowpark import Session
    import snowflake.snowpark.functions as F
    SNOWPARK_AVAILABLE = True
except ImportError:
    Session = None            # type: ignore[assignment]
    F = None                  # type: ignore[assignment]
    SNOWPARK_AVAILABLE = False
    logger.warning("snowflake-snowpark-python no instalado")

# ============================================================================
# ⚠️ CONFIGURACIÓN MULTI-PAÍS — DATABASE Y SCHEMA POR CAPA ⚠️
# Ref: Manual Nomenclatura v1.1.0 § 3.2 / AGENTS.MD § 2.3
# ============================================================================
PAISES_CONFIG: Dict[str, Dict[str, Any]] = {
    "CHILE": {
        "sql": {
            "server":       r"IBMSQLN1\DynamicsChile",
            "db":           "GPCPR",
            "user_env":     "MSSQL_CHILE_USER",
            "password_env": "MSSQL_CHILE_PASSWORD",
        },
        "snowflake": {
            "database":      "DEV_LND",
            "database_stg":  "DEV_STG",
            "schema_lnd":    "_ERP_CHI",
            "schema_stg":    "GNM_CHI",
            "database_cns":  "DEV_CNS_CHI",
            "schema_cns":    "FACTURACION",
        },
    },
    "COLOMBIA": {
        "sql": {
            "server":       r"IBMSQLN1\DynamicsColombia",
            "db":           "GPCOP",
            "user_env":     "MSSQL_COLOMBIA_USER",
            "password_env": "MSSQL_COLOMBIA_PASSWORD",
        },
        "snowflake": {
            "database":      "DEV_LND",
            "database_stg":  "DEV_STG",
            "schema_lnd":    "_ERP_COL",
            "schema_stg":    "GNM_COL",
            "database_cns":  "DEV_CNS_COL",
            "schema_cns":    "FACTURACION",
        },
    },
    "ECUADOR": {
        "sql": {
            "server":       r"IBMSQLN1\DynamicsEcuador",
            "db":           "GPECP",
            "user_env":     "MSSQL_ECUADOR_USER",
            "password_env": "MSSQL_ECUADOR_PASSWORD",
        },
        "snowflake": {
            "database":      "DEV_LND",
            "database_stg":  "DEV_STG",
            "schema_lnd":    "_ERP_ECU",
            "schema_stg":    "GNM_ECU",
            "database_cns":  "DEV_CNS_ECU",
            "schema_cns":    "FACTURACION",
        },
    },
    "PERU": {
        "sql": {
            "server":       r"IBMSQLN1\DynamicsPeru",
            "db":           "GPPER",
            "user_env":     "MSSQL_PERU_USER",
            "password_env": "MSSQL_PERU_PASSWORD",
        },
        "snowflake": {
            "database":      "DEV_LND",
            "database_stg":  "DEV_STG",
            "schema_lnd":    "_ERP_PER",
            "schema_stg":    "GNM_PER",
            "database_cns":  "DEV_CNS_PER",
            "schema_cns":    "FACTURACION",
        },
    },
}

# ============================================================================
# TABLAS TÉCNICAS PARA LANDING (SIN SUFIJO — Req. B / Manual 5.2)
# ============================================================================
TABLAS_TECNICAS_LND: List[str] = [
    "MOVGC_VTDOCUMENTOVTACAB",
    "MOVGC_VTDOCUMENTOVTADET",
    "MAEGC_PRODUCTOEQUIV",
    "RM00101",
    "IV00101",
    "SOP30200",
    "SOP30300",
    "movGC_DocumentoxDistribucion",
    "maeGC_cfEstado",
    "maeGC_cfTipoDocumento",
    "RM00201",
    "maeGC_cfConcepto",
    "maeGC_Producto",
    "maeGC_Marc",
]

# ============================================================================
# CONFIGURACIÓN DE REPORTES — 11 REPORTES (CAPA CNS)
# Ref: AGENTS.MD § 7 / Manual 9.1 / Req. B (required_tables SIN sufijo)
# ============================================================================
REPORTES_CONFIG: Dict[str, Dict[str, Any]] = {
    "👥 Listar Clientes": {
        "sp": "uspGC_ListarClientesMACROS",
        "sql": """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT LTRIM(RTRIM(A.CUSTNMBR)) AS 'Cod. Cliente',
                   LTRIM(RTRIM(A.CUSTNAME))  AS 'Razón',
                   LTRIM(RTRIM(A.ADDRESS1))  AS 'Dirección',
                   LTRIM(RTRIM(A.COUNTRY))   AS 'Pais',
                   LTRIM(RTRIM(A.CITY))      AS 'Ciudad',
                   LTRIM(RTRIM(A.[STATE]))   AS 'Estado',
                   LTRIM(RTRIM(A.PYMTRMID))  AS 'Crédito',
                   LTRIM(RTRIM(A.CURNCYID))  AS 'Moneda',
                   ISNULL(A.CRLMTAMT, 0)     AS 'Cupo',
                   CASE WHEN A.INACTIVE = 1 THEN 'SI' ELSE 'NO' END AS 'Inactivo',
                   A.CREATDDT                AS 'Fec. Creación'
            FROM RM00101 A WITH (NOLOCK, INDEX(0))
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        "date": False,
        "target_table":    "CTE_CLIENTES",
        "cns_table":       "CTE_CLIENTES_CNS",
        "required_tables": ["RM00101"],
        "python_mode":     True,  # Soporta ejecución Snowpark
    },
    "📦 Listar Productos Detallado": {
        "sp": "uspGC_ListarProductoDetalladoMACROS",
        "sql": """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT RTRIM(A.cProducto)  AS [Cod. Atlas],
                   RTRIM(A.dProducto)  AS [LATAM - Descripción],
                   RTRIM(B.dLinea)     AS [Línea],
                   RTRIM(C.dMarca)     AS [Marca],
                   A.cCategoria        AS [Categoría],
                   CASE WHEN A.eActivo = 1 THEN 'SI' ELSE 'NO' END AS [Activo],
                   A.iCostoUniOrg      AS [FOB]
            FROM maeGC_Producto A WITH (NOLOCK, INDEX(0))
            INNER JOIN maeGC_Linea B  WITH (NOLOCK, INDEX(0)) ON B.cLinea = A.cLinea
            INNER JOIN maeGC_Marca C  WITH (NOLOCK, INDEX(0)) ON C.cMarca = A.cMarca
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        "date": False,
        "target_table":    "INV_PRODUCTO_DET",
        "cns_table":       "INV_PRODUCTO_DET_CNS",
        "required_tables": ["maeGC_Producto", "maeGC_Linea", "maeGC_Marca"],
        "python_mode":     True,  # Soporta ejecución Snowpark
    },
    "📊 Reporte Único de Ventas": {
        "sp": "uspGC_RptReporteUnicoDeVentasMACROS",
        "sql": """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT cab.cSerie + '-' + CAST(cab.nCorrelativo AS VARCHAR) AS NumeroDocumento,
                   cab.fEmision      AS FechaDocumento,
                   cab.cCliente      AS CodigoCliente,
                   cab.dCliente      AS NombreCliente,
                   det.cProductoVta  AS CodigoProducto,
                   det.nCantidad     AS Cantidad,
                   det.nTotalOrig    AS PrecioExtendido,
                   det.nSubTotalOrig AS SubTotal,
                   det.nImpuestoOrig AS Impuesto
            FROM dbo.movGC_VtDocumentoVtaCab  cab WITH (NOLOCK, INDEX(0))
            INNER JOIN dbo.movGC_VtDocumentoVtaDet det WITH (NOLOCK, INDEX(0))
                ON cab.cSerie = det.cSerie AND cab.nCorrelativo = det.nCorrelativo
            WHERE cab.fEmision BETWEEN %s AND %s
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        "date": True,
        "target_table":    "VTA_REPORTE_UNICO",
        "cns_table":       "VTA_REPORTE_UNICO_CNS",
        "required_tables": ["movGC_VtDocumentoVtaCab", "movGC_VtDocumentoVtaDet"],
        "python_mode":     True,  # Soporta ejecución Snowpark
    },
    "📋 Lista Stock por Almacén y Lote": {
        "sp": "uspGC_ListarStockXAlmacenLoteMACROS",
        "sql": """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT RTRIM(A.cAlmacen) AS cAlmacen,
                   RTRIM(B.cProducto) AS cProducto,
                   B.cLote, B.fVencimiento, B.nExistencia, B.nDisponible
            FROM maeGC_InvAlmacen A WITH (NOLOCK, INDEX(0))
            INNER JOIN maeGC_InvLote B WITH (NOLOCK, INDEX(0)) ON A.cAlmacen = B.cAlmacen
            WHERE B.nExistencia > 0
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        "date": False,
        "target_table":    "INV_STOCK_ALMACEN",
        "cns_table":       "INV_STOCK_ALMACEN_CNS",
        "required_tables": ["maeGC_InvAlmacen", "maeGC_InvLote"],
        "python_mode":     True,  # Soporta ejecución Snowpark
    },
    "💰 Obtener Precio Lista": {
        "sp": "uspGC_ObtenerPrecioListaMACROS",
        "sql": """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT RTRIM(LTRIM(B.cCliente))    AS CLIENTE,
                   RTRIM(LTRIM(E.cProducto))   AS PRODUCTO,
                   B.iPrecioSugerido            AS PRECIO
            FROM [dbo].[maeGC_CfListaPrecioDet] B WITH (NOLOCK, INDEX(0))
            INNER JOIN maeGC_Producto E WITH (NOLOCK, INDEX(0)) ON B.cProducto = E.cProducto
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        "date": False,
        "target_table":    "INV_PRECIO_LISTA",
        "cns_table":       "INV_PRECIO_LISTA_CNS",
        "required_tables": ["maeGC_CfListaPrecioDet", "maeGC_Producto"],
        "python_mode":     True,  # Soporta ejecución Snowpark
    },
    "💵 Reporte Cartera": {
        "sp": "usp_ReporteCarteraMACROS",
        "sql": """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT LTRIM(RTRIM(A.CUSTNMBR)) AS 'Número de cliente',
                   LTRIM(RTRIM(A.DOCNUMBR)) AS 'Numero de documento',
                   A.DOCDATE                AS 'Fecha del documento',
                   A.ORTRXAMT               AS 'Monto Original',
                   A.CURTRXAM               AS 'Monto Actual'
            FROM RM20101 A WITH (NOLOCK, INDEX(0))
            WHERE A.DOCDATE BETWEEN %s AND %s
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        "date": True,
        "target_table":    "FIN_CARTERA",
        "cns_table":       "FIN_CARTERA_CNS",
        "required_tables": ["RM20101"],
        "python_mode":     True,  # Soporta ejecución Snowpark
    },
    " Lista Documento Vta Detallada": {
        "sp": "uspGC_ListarDocumentoVtaDetalladaMACROS",
        "sql": """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT A.cDocumentoVtaCab          AS [Número Documento],
                   A.fEmision                  AS [Fecha],
                   C.cProductoVta              AS [Cód. Producto],
                   C.nUnidades                 AS [Unidades],
                   ISNULL(C.iSubTotAjuOrg + C.iTotImpAjuOrg, 0) AS [Total]
            FROM dbo.movGC_VtDocumentoVtaCab A   WITH (NOLOCK, INDEX(0))
            INNER JOIN dbo.movGC_VtDocumentoVtaDet C WITH (NOLOCK, INDEX(0))
                ON A.cDocumentoVtaCab = C.cDocumentoVtaCab
            WHERE A.fEmision BETWEEN %s AND %s
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        "date": True,
        "target_table":    "VTA_DOCUMENTO_DET",
        "cns_table":       "VTA_DOCUMENTO_DET_CNS",
        "required_tables": ["movGC_VtDocumentoVtaCab", "movGC_VtDocumentoVtaDet"],
    },
    "💲 Lista Diferencia Precios": {
        "sp": "uspGC_ListarDiferenciaPreciosMACROS",
        "sql": """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT A.fEmision, A.cOCCliente, B.cProducto, B.nCantidad, B.iUnitario
            FROM [dbo].[movGC_VtDocumentoVtaCab] A WITH (NOLOCK, INDEX(0))
            INNER JOIN [dbo].[movGC_VtDocumentoVtaDet] B WITH (NOLOCK, INDEX(0))
                ON A.[cDocumentoVtaCab] = B.[cDocumentoVtaCab]
            WHERE A.[fEmision] BETWEEN %s AND %s
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        "date": True,
        "target_table":    "VTA_DIFERENCIA_PRECIOS",
        "cns_table":       "VTA_DIFERENCIA_PRECIOS_CNS",
        "required_tables": ["movGC_VtDocumentoVtaCab", "movGC_VtDocumentoVtaDet"],
    },
    "📈 Fill Rate por Cliente Producto": {
        "sp": "uspGC_ListarFillRateXClienteProductoMACROS",
        "sql": """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT h.CUSTNMBR,
                   d.ITEMNMBR,
                   SUM(d.QUANTITY)  AS PEDIDA,
                   SUM(d.QTYTOINV) AS ENTREGADA
            FROM SOP30200 h WITH (NOLOCK, INDEX(0))
            INNER JOIN SOP30300 d WITH (NOLOCK, INDEX(0)) ON h.SOPNUMBE = d.SOPNUMBE
            WHERE h.DOCDATE BETWEEN %s AND %s
            GROUP BY h.CUSTNMBR, d.ITEMNMBR
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        "date": True,
        "target_table":    "VTA_FILL_RATE",
        "cns_table":       "VTA_FILL_RATE_CNS",
        "required_tables": ["SOP30200", "SOP30300"],
    },
    "📖 Reporte Libro Diario": {
        "sp": "uspLOC_RptLibroDiarioMACROS",
        "sql": """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT A.JRNENTRY  AS [Asiento],
                   A.REFRENCE  AS [Referencia],
                   A.TRXDATE   AS [Fecha],
                   A.DEBITAMT,
                   A.CRDTAMNT,
                   A.ACTNUMST  AS [Cuenta]
            FROM uvwLOC_GL20000_GL30000 A WITH (NOLOCK, INDEX(0))
            WHERE A.TRXDATE BETWEEN %s AND %s
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        "date": True,
        "target_table":    "FIN_LIBRO_DIARIO",
        "cns_table":       "FIN_LIBRO_DIARIO_CNS",
        "required_tables": ["uvwLOC_GL20000_GL30000"],
        "python_mode":     True,  # Soporta ejecución Snowpark
    },
    "🏦 Cuenta Contraloría": {
        "sp": "usp_CuentaContraloriaMACROS",
        "sql": """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT A.JRNENTRY          AS 'Entrada de diario',
                   A.TRXDATE           AS 'Fecha Trans.',
                   LTRIM(RTRIM(B.ACTNUMBR_1)) AS 'Numero de cuenta',
                   A.DEBITAMT,
                   A.CRDTAMNT
            FROM GL20000 A WITH (NOLOCK, INDEX(0))
            INNER JOIN GL00100 B WITH (NOLOCK, INDEX(0)) ON A.ACTINDX = B.ACTINDX
            WHERE A.TRXDATE BETWEEN %s AND %s
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        "date": True,
        "target_table":    "FIN_CUENTA_CONTRALORIA",
        "cns_table":       "FIN_CUENTA_CONTRALORIA_CNS",
        "required_tables": ["GL20000", "GL00100"],
        "python_mode":     True,  # Soporta ejecución Snowpark
    },
}

# ============================================================================
# CREDENCIALES SNOWFLAKE DESDE .ENV
# ============================================================================
SNOWFLAKE_CONFIG: Dict[str, Optional[str]] = {
    "account":   os.getenv("SNOWFLAKE_ACCOUNT"),
    "user":      os.getenv("SNOWFLAKE_USER"),
    "password":  os.getenv("SNOWFLAKE_PASSWORD"),
    "warehouse": os.getenv("SNOWFLAKE_WAREHOUSE", "GENOMMA"),
    "role":      os.getenv("SNOWFLAKE_ROLE"),
}

# ============================================================================
# MODELOS DE DATOS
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
# NORMALIZACIÓN — FASE 2 (Manual Nomenclatura Snowflake v1.1.0 § 9.1)
# ============================================================================
def normalize_text(text: str) -> str:
    # ============================================================================
    # Función         : normalize_text
    # Descripción     : Normaliza texto a formato válido Snowflake (FASE 2)
    #                   Reglas: año→ANIO, ñ→N, eliminar acentos, MAYÚSCULAS
    # Fecha           : 2026-02-19
    # Versión         : 8.0.0
    # Lenguaje        : Python 3.10+
    # Conexiones      : validate_column_name, validate_table_name, validate_schema_name
    # Ingesta         : text (str) — texto a normalizar
    # Devolución      : str — texto normalizado
    # Uso             : normalize_text("año fiscal") → "ANIO FISCAL"
    # ============================================================================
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
    # ============================================================================
    # Función     : validate_column_name
    # Descripción : Valida y normaliza nombre de columna según Manual § 9.1
    # Fecha       : 2026-02-19 / Versión: 8.0.0
    # Ingesta     : name (str), max_length (int, default 128)
    # Devolución  : str — nombre de columna válido para Snowflake
    # ============================================================================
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
    # ============================================================================
    # Función     : validate_table_name
    # Descripción : Valida y normaliza nombre de tabla según Manual § 5.2
    # Fecha       : 2026-02-19 / Versión: 8.0.0
    # Ingesta     : name (str), max_length (int, default 50)
    # Devolución  : str — nombre de tabla válido para Snowflake (SIN sufijos)
    # ============================================================================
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
    # ============================================================================
    # Función     : validate_schema_name
    # Descripción : Valida y normaliza nombre de schema según Manual § 4.2
    #               IMPORTANTE: preserva underscore inicial (_ERP_CHI es válido)
    # Fecha       : 2026-02-19 / Versión: 8.0.0
    # Ingesta     : name (str), max_length (int, default 30)
    # Devolución  : str — nombre de schema válido
    # ============================================================================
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


# ============================================================================
# HELPERS DE CONFIGURACIÓN
# ============================================================================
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


def get_snowflake_db_schema(pais: str, capa: str = "lnd") -> Tuple[str, str]:
    # ============================================================================
    # Función     : get_snowflake_db_schema
    # Descripción : Devuelve (database, schema) para un país y capa específica
    #               LND → DEV_LND | STG → DEV_STG | CNS → DEV_CNS_{PAIS}
    # Fecha       : 2026-02-19 / Versión: 8.0.0
    # Conexiones  : PAISES_CONFIG, validate_schema_name
    # Ingesta     : pais (str), capa (str: "lnd"|"stg"|"cns")
    # Devolución  : Tuple[str, str] — (database, schema)
    # ============================================================================
    cfg = PAISES_CONFIG.get(pais, {}).get("snowflake", {})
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

    schema = cfg.get(schema_key) or SNOWFLAKE_CONFIG.get(f"schema_{pais.lower()}", "_ERP_CHI")

    if not database or not str(database).strip():
        raise ValueError(f"Database vacío para {pais} (capa: {capa})")
    if not schema or not str(schema).strip():
        raise ValueError(f"Schema vacío para {pais} (capa: {capa})")

    schema_normalized = validate_schema_name(str(schema), max_length=30)
    if not schema_normalized.strip():
        raise ValueError(f"Schema resultó vacío tras normalizar para {pais} ({capa})")

    return str(database).strip(), schema_normalized


def resolve_mssql_credentials(
    pais: str,
) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    """Resolver credenciales SQL Server desde .env para un país."""
    cfg = PAISES_CONFIG.get(pais, {}).get("sql", {})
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


def resolve_snowflake_credentials(pais: str = "CHILE") -> Tuple[Optional[Dict], Optional[str]]:
    """Resolver credenciales Snowflake desde .env."""
    required = ["account", "user", "password"]
    missing  = [k for k in required if not SNOWFLAKE_CONFIG.get(k)]
    if missing:
        return None, f"Faltan credenciales Snowflake: {', '.join(missing)}"
    try:
        database, schema = get_snowflake_db_schema(pais, capa="lnd")
    except ValueError as exc:
        return None, str(exc)
    return {
        "account":   SNOWFLAKE_CONFIG["account"],
        "user":      SNOWFLAKE_CONFIG["user"],
        "password":  SNOWFLAKE_CONFIG["password"],
        "warehouse": SNOWFLAKE_CONFIG["warehouse"],
        "database":  database,
        "schema":    schema,
        "role":      SNOWFLAKE_CONFIG["role"],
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
        server, user, password, database = resolve_mssql_credentials(pais)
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
                    "ApplicationIntent=ReadOnly;Packet Size=4096;"
                )
                conn = pyodbc.connect(conn_str, timeout=600)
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
        config, err = resolve_snowflake_credentials(pais)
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
            database, schema = get_snowflake_db_schema(pais, capa="lnd")
            nov_table = f"{database}.{schema}.NOV_{pais}"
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
            self.snowflake_conn.commit()
            cur.close()
            logger.info(f"[Novedad] {pais} | {tipo} | {objeto}")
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
            database, schema = get_snowflake_db_schema(pais, capa="lnd")
            nov_table = f"{database}.{schema}.NOV_{pais}"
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
            database, schema = get_snowflake_db_schema(pais, capa="lnd")
            nov_table = f"{database}.{schema}.NOV_{pais}"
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
            col_stats: Dict[str, Any] = {
                "tipo":      str(serie.dtype),
                "nulos":     null_count,
                "nulos_pct": round((null_count / len(df)) * 100, 2) if len(df) > 0 else 0,
                "unicos":    int(serie.nunique()),
                "ejemplo":   str(serie.dropna().iloc[0]) if serie.dropna().shape[0] > 0 else None,
            }
            if pd.api.types.is_numeric_dtype(serie):
                col_stats["min"] = float(serie.min()) if null_count < len(df) else None
                col_stats["max"] = float(serie.max()) if null_count < len(df) else None
                col_stats["std"] = round(float(serie.std()), 4) if null_count < len(df) else None
            report["columnas"][col] = col_stats
        return report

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

    def __init__(self, snowflake_conn: Any = None) -> None:
        self.snowflake_conn  = snowflake_conn
        self.execution_id    = str(uuid.uuid4())
        self.git_sha         = get_git_sha()
        self.rules_hash      = calculate_hash(json.dumps(REPORTES_CONFIG, sort_keys=True))
        self.current_user    = os.getenv("USERNAME", os.getenv("USER", "ETL_SERVICE"))
        self.novedades_agent = NovedadesAgent(snowflake_conn)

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
            database, schema = get_snowflake_db_schema(pais, capa=capa)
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
            database, schema = get_snowflake_db_schema(pais, capa="lnd")
            cur = self.snowflake_conn.cursor()
            estado: Dict[str, bool] = {}
            for tabla in TABLAS_TECNICAS_LND:
                table_norm = validate_table_name(tabla)
                try:
                    cur.execute(
                        f"SHOW TABLES LIKE '{table_norm}' IN SCHEMA {database}.{schema}"
                    )
                    estado[tabla] = len(cur.fetchall()) > 0
                except Exception:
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
        self, pais: str, table_name: str, chunk_size: int = 10_000
    ) -> QueryResult:
        # ============================================================================
        # Función     : download_table
        # Descripción : Descarga tabla desde SQL Server con chunking (AGENTS.MD § 7.2)
        #               Log de progreso cada 50K filas
        # Fecha       : 2026-02-19 / Versión: 8.0.0
        # Ingesta     : pais (str), table_name (str), chunk_size (int, default 10000)
        # Devolución  : QueryResult con DataFrame normalizado + metaatributos auditoría
        # ============================================================================
        t0 = datetime.now()
        query = (
            "SET NOCOUNT ON; SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED; "
            f"SELECT * FROM {table_name} WITH (NOLOCK, INDEX(0)) "
            "OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);"
        )
        try:
            with ConnectionAgent.mssql_context(pais) as (conn, _):
                cur = conn.cursor()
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
                return QueryResult(success=True, dataframe=pd.DataFrame(), rows=0)

            df = pd.concat(chunks, ignore_index=True)
            df.columns = [validate_column_name(c) for c in df.columns]
            now_ts = datetime.now()
            df["CREATED_AT"]  = now_ts
            df["CREATED_USR"] = self.current_user
            df["UPDATED_AT"]  = now_ts
            df["UPDATED_USR"] = self.current_user
            elapsed = (datetime.now() - t0).total_seconds()
            logger.info(f"[{pais}] {table_name}: {total:,} filas en {elapsed:.1f}s")
            return QueryResult(success=True, dataframe=df, rows=total)
        except Exception as exc:
            msg = str(exc)
            logger.error(f"Error descargando {table_name} ({pais}): {msg}")
            self.novedades_agent.registrar_novedad(pais, "ERROR_DESCARGA", table_name, msg)
            return QueryResult(success=False, error=msg)

    def execute_to_lnd(self, pais: str, table_name: str, df: pd.DataFrame) -> Tuple[bool, str]:
        """Cargar DataFrame a capa LND en Snowflake (SIN sufijo — Req. B)."""
        if not self.snowflake_conn:
            return False, "Sin conexión a Snowflake"
        try:
            database, schema = get_snowflake_db_schema(pais, capa="lnd")
            tbl = validate_table_name(table_name)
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
            database, schema = get_snowflake_db_schema(pais, capa="stg")
            stg_tbl     = f"{validate_table_name(source_table)}_S"
            stg_tbl_old = f"{validate_table_name(source_table)}_S_OLD"
            cur = self.snowflake_conn.cursor()

            if self._check_table_exists(database, schema, stg_tbl):
                if self._check_table_exists(database, schema, stg_tbl_old):
                    try:
                        cur.execute(f"DROP TABLE IF EXISTS {database}.{schema}.{stg_tbl_old}")
                        self.snowflake_conn.commit()
                    except Exception as exc:
                        logger.warning(f"No se pudo borrar {stg_tbl_old}: {exc}")
                try:
                    cur.execute(
                        f"ALTER TABLE {database}.{schema}.{stg_tbl} RENAME TO {stg_tbl_old}"
                    )
                    self.snowflake_conn.commit()
                except Exception as exc:
                    cur.close()
                    return False, f"No se pudo renombrar {stg_tbl}: {exc}"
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
                    error=f"Tablas faltantes en LND: {', '.join(faltantes)}",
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
            
            if faltantes:
                return QueryResult(
                    success=False,
                    error=f"Tablas faltantes en LND: {', '.join(faltantes)}",
                )
            
            # Crear sesión Snowpark con credenciales desde .env
            database_lnd, schema_lnd = get_snowflake_db_schema(pais, capa="lnd")
            
            # Obtener credenciales usando la función existente
            creds, err_creds = resolve_snowflake_credentials(pais)
            if err_creds or not creds:
                return QueryResult(success=False, error=f"Error obteniendo credenciales: {err_creds}")
            
            # Configurar sesión Snowpark con database/schema de LND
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
            
            # Ejecutar función específica del reporte
            if report_name == "📊 Reporte Único de Ventas":
                df = self._execute_reporte_ventas_snowpark(session, pais, params)
            elif report_name == "👥 Listar Clientes":
                df = self._execute_listar_clientes_snowpark(session, pais, params)
            elif report_name == "📦 Listar Productos Detallado":
                df = self._execute_listar_productos_snowpark(session, pais, params)
            elif report_name == "📋 Lista Stock por Almacén y Lote":
                df = self._execute_listar_stock_snowpark(session, pais, params)
            elif report_name == "💰 Obtener Precio Lista":
                df = self._execute_obtener_precio_lista_snowpark(session, pais, params)
            elif report_name == "💵 Reporte Cartera":
                df = self._execute_reporte_cartera_snowpark(session, pais, params)
            elif report_name == "� Cuenta Contraloría":
                df = self._execute_cuenta_contraloria_snowpark(session, pais, params)
            elif report_name == "📖 Reporte Libro Diario":
                df = self._execute_libro_diario_snowpark(session, pais, params)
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

    def _execute_reporte_ventas_snowpark(
        self, session: Any, pais: str, params: Optional[List[Any]]
    ) -> pd.DataFrame:
        # ============================================================================
        # Función         : _execute_reporte_ventas_snowpark
        # Descripción     : Implementación Snowpark del Reporte Único de Ventas
        #                   Lee de DEV_LND._ERP_{PAIS}, escribe en DEV_CNS_{PAIS}.FACTURACION
        # Fecha           : 2026-02-19
        # Versión         : 8.1.0 - Corregido con columnas reales
        # Conexiones      : Snowpark Session
        # Ingesta         : session (Session), pais (str), params (List[Any] | None)
        # Devolución      : pd.DataFrame
        # ============================================================================
        
        # Validar parámetros de fecha
        if not params or len(params) < 2:
            raise ValueError("Se requieren 2 parámetros: fecha_desde, fecha_hasta")
        
        f_desde, f_hasta = params[0], params[1]
        
        # Cargar tablas desde LND con filtro de fecha
        df_cab = session.table("MOVGC_VTDOCUMENTOVTACAB").filter(
            F.col("FEMISION").between(f_desde, f_hasta)
        )
        
        df_det = session.table("MOVGC_VTDOCUMENTOVTADET")
        
        # JOIN usando columnas correctas: CDOCUMENTOVTACAB y CTIPODOCUMENTO
        df_final = df_cab.join(
            df_det,
            (df_cab["CDOCUMENTOVTACAB"] == df_det["CDOCUMENTOVTACAB"]) & 
            (df_cab["CTIPODOCUMENTO"] == df_det["CTIPODOCUMENTO"]),
            "inner"
        )
        
        # Seleccionar y transformar columnas según estructura real
        df_resultado = df_final.select(
            F.concat(
                df_cab["CDOCUMENTOVTACAB"],
                F.lit(" - "),
                df_cab["CTIPODOCUMENTO"]
            ).alias("NUMERODOCUMENTO"),
            df_cab["FEMISION"].alias("FECHADOCUMENTO"),
            df_cab["CCLIENTE"].alias("CODIGOCLIENTE"),
            df_cab["DRAZSOCIAL"].alias("NOMBRECLIENTE"),
            df_det["CPRODUCTOVTA"].alias("CODIGOPRODUCTO"),
            df_det["NUNIDADES"].alias("CANTIDAD"),
            F.coalesce(
                df_det["ISUBTOTAJUORG"] + df_det["ITOTIMPAJUORG"],
                F.lit(0)
            ).alias("PRECIOEXTENDIDO"),
            F.coalesce(df_det["ISUBTOTAJUORG"], F.lit(0)).alias("SUBTOTAL"),
            F.coalesce(df_det["ITOTIMPAJUORG"], F.lit(0)).alias("IMPUESTO")
        )
        
        # Guardar en CNS
        database_cns, schema_cns = get_snowflake_db_schema(pais, capa="cns")
        cns_table = f"{database_cns}.{schema_cns}.VTA_REPORTE_UNICO_CNS"
        
        df_resultado.write.mode("overwrite").save_as_table(cns_table)
        
        # Convertir a Pandas para retorno
        return df_resultado.to_pandas()

    def _execute_listar_clientes_snowpark(
        self, session: Any, pais: str, params: Optional[List[Any]]
    ) -> pd.DataFrame:
        # ============================================================================
        # Función         : _execute_listar_clientes_snowpark
        # Descripción     : Implementación Snowpark de Listar Clientes
        #                   Lee de DEV_LND._ERP_{PAIS}.RM00101 y RM00106
        # Fecha           : 2026-02-19
        # Versión         : 8.1.0
        # Conexiones      : Snowpark Session
        # Ingesta         : session (Session), pais (str), params (List[Any] | None)
        # Devolución      : pd.DataFrame con listado de clientes
        # Uso             : Convertido de uspGC_ListarClientesMACROS
        # ============================================================================
        
        # Cargar tablas principales de clientes
        df_clientes = session.table("RM00101")
        df_emails = session.table("RM00106")
        
        # LEFT JOIN por CUSTNMBR
        df_resultado = df_clientes.join(
            df_emails,
            df_clientes["CUSTNMBR"] == df_emails["CUSTNMBR"],
            "left"
        )
        
        # Seleccionar y transformar columnas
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
        
        # Guardar en CNS
        database_cns, schema_cns = get_snowflake_db_schema(pais, capa="cns")
        cns_table = f"{database_cns}.{schema_cns}.CTE_CLIENTES_CNS"
        
        df_final.write.mode("overwrite").save_as_table(cns_table)
        
        # Convertir a Pandas para retorno
        return df_final.to_pandas()

    def _execute_listar_productos_snowpark(
        self, session: Any, pais: str, params: Optional[List[Any]]
    ) -> pd.DataFrame:
        # ============================================================================
        # Función         : _execute_listar_productos_snowpark
        # Descripción     : Implementación Snowpark de Listar Productos Detallado
        #                   Lee de DEV_LND._ERP_{PAIS}: maeGC_Producto, maeGC_Linea, maeGC_Marca
        # Fecha           : 2026-02-19
        # Versión         : 8.1.0
        # Conexiones      : Snowpark Session
        # Ingesta         : session (Session), pais (str), params (List[Any] | None)
        # Devolución      : pd.DataFrame con listado de productos detallado
        # Uso             : Convertido de uspGC_ListarProductoDetalladoMACROS
        # ============================================================================
        
        # Cargar tablas maestras
        df_producto = session.table("MAEGC_PRODUCTO")
        df_linea = session.table("MAEGC_LINEA")
        df_marca = session.table("MAEGC_MARCA")
        
        # JOIN: Producto INNER JOIN Linea INNER JOIN Marca
        df_temp1 = df_producto.join(
            df_linea,
            df_producto["CLINEA"] == df_linea["CLINEA"],
            "inner"
        )
        
        df_resultado = df_temp1.join(
            df_marca,
            df_producto["CMARCA"] == df_marca["CMARCA"],
            "inner"
        )
        
        # Seleccionar y transformar columnas
        df_final = df_resultado.select(
            F.trim(df_producto["CPRODUCTO"]).alias("COD_ATLAS"),
            F.trim(df_producto["DPRODUCTO"]).alias("DESCRIPCION_LATAM"),
            F.trim(df_linea["DLINEA"]).alias("LINEA"),
            F.trim(df_marca["DMARCA"]).alias("MARCA"),
            df_producto["CCATEGORIA"].alias("CATEGORIA"),
            F.when(df_producto["EACTIVO"] == 1, F.lit("SI")).otherwise(F.lit("NO")).alias("ACTIVO"),
            df_producto["ICOSTOUNIORG"].alias("FOB")
        )
        
        # Guardar en CNS
        database_cns, schema_cns = get_snowflake_db_schema(pais, capa="cns")
        cns_table = f"{database_cns}.{schema_cns}.INV_PRODUCTO_DET_CNS"
        
        df_final.write.mode("overwrite").save_as_table(cns_table)
        
        # Convertir a Pandas para retorno
        return df_final.to_pandas()

    def _execute_listar_stock_snowpark(
        self, session: Any, pais: str, params: Optional[List[Any]]
    ) -> pd.DataFrame:
        # ============================================================================
        # Función         : _execute_listar_stock_snowpark
        # Descripción     : Implementación Snowpark de Lista Stock por Almacén y Lote
        #                   Lee de DEV_LND._ERP_{PAIS}: maeGC_InvAlmacen, maeGC_InvLote
        # Fecha           : 2026-02-19
        # Versión         : 8.1.0
        # Conexiones      : Snowpark Session
        # Ingesta         : session (Session), pais (str), params (List[Any] | None)
        # Devolución      : pd.DataFrame con listado de stock por almacén y lote
        # Uso             : Convertido de uspGC_ListarStockXAlmacenLoteMACROS
        # ============================================================================
        
        # Cargar tablas de inventario
        df_almacen = session.table("MAEGC_INVALMACEN")
        df_lote = session.table("MAEGC_INVLOTE")
        
        # INNER JOIN por cAlmacen con filtro nExistencia > 0
        df_resultado = df_almacen.join(
            df_lote,
            df_almacen["CALMACEN"] == df_lote["CALMACEN"],
            "inner"
        ).filter(df_lote["NEXISTENCIA"] > 0)
        
        # Seleccionar y transformar columnas
        df_final = df_resultado.select(
            F.trim(df_almacen["CALMACEN"]).alias("ALMACEN"),
            F.trim(df_lote["CPRODUCTO"]).alias("PRODUCTO"),
            df_lote["CLOTE"].alias("LOTE"),
            df_lote["FVENCIMIENTO"].alias("FECHA_VENCIMIENTO"),
            df_lote["NEXISTENCIA"].alias("EXISTENCIA"),
            df_lote["NDISPONIBLE"].alias("DISPONIBLE")
        )
        
        # Guardar en CNS
        database_cns, schema_cns = get_snowflake_db_schema(pais, capa="cns")
        cns_table = f"{database_cns}.{schema_cns}.INV_STOCK_ALMACEN_CNS"
        
        df_final.write.mode("overwrite").save_as_table(cns_table)
        
        # Convertir a Pandas para retorno
        return df_final.to_pandas()

    def _execute_obtener_precio_lista_snowpark(
        self, session: Any, pais: str, params: Optional[List[Any]]
    ) -> pd.DataFrame:
        # ============================================================================
        # Función         : _execute_obtener_precio_lista_snowpark
        # Descripción     : Implementación Snowpark de Obtener Precio Lista
        #                   Lee de DEV_LND._ERP_{PAIS}: maeGC_CfListaPrecioCab, Det, RM00101, maeGC_Producto
        # Fecha           : 2026-02-19
        # Versión         : 8.1.0
        # Conexiones      : Snowpark Session
        # Ingesta         : session (Session), pais (str), params (List[Any] | None)
        # Devolución      : pd.DataFrame con listado de precios por cliente y producto
        # Uso             : Convertido de uspGC_ObtenerPrecioListaMACROS (versión simplificada)
        # ============================================================================
        
        # Cargar tablas maestras
        df_precio_cab = session.table("MAEGC_CFLISTAPRECIOCAB")
        df_precio_det = session.table("MAEGC_CFLISTAPRECIODET")
        df_clientes = session.table("RM00101")
        df_productos = session.table("MAEGC_PRODUCTO")
        
        # Obtener cListaPrecio activo
        df_lista_activa = df_precio_cab.filter(df_precio_cab["EACTIVO"] == 1)
        
        # JOIN para obtener precios: ListaPrecioDet INNER JOIN Clientes INNER JOIN Productos
        # Filtrar solo componente NETO y clientes no ICO
        df_temp1 = df_precio_det.join(
            df_lista_activa,
            df_precio_det["CLISTAPRECIO"] == df_lista_activa["CLISTAPRECIO"],
            "inner"
        ).filter(df_precio_det["CCOMPONENTE"] == "NETO")
        
        df_temp2 = df_temp1.join(
            df_clientes,
            df_precio_det["CCLIENTE"] == df_clientes["CUSTNMBR"],
            "inner"
        ).filter(~df_clientes["CUSTCLAS"].isin(["ICO", "EMP", "OTR"]))
        
        df_resultado = df_temp2.join(
            df_productos,
            df_precio_det["CPRODUCTO"] == df_productos["CPRODUCTO"],
            "inner"
        ).filter(df_productos["CLINEA"] != "INSUMOS")
        
        # Seleccionar y transformar columnas
        df_final = df_resultado.select(
            F.trim(df_clientes["CUSTNMBR"]).alias("CLIENTE"),
            F.trim(df_clientes["CUSTNAME"]).alias("RAZON_SOCIAL"),
            F.trim(df_productos["CPRODUCTO"]).alias("PRODUCTO"),
            F.trim(df_productos["DPRODUCTO"]).alias("DESCRIPCION"),
            df_precio_det["IUNITARIO"].alias("PRECIO"),
            F.lit("LISTA").alias("CANAL")
        )
        
        # Guardar en CNS
        database_cns, schema_cns = get_snowflake_db_schema(pais, capa="cns")
        cns_table = f"{database_cns}.{schema_cns}.INV_PRECIO_LISTA_CNS"
        
        df_final.write.mode("overwrite").save_as_table(cns_table)
        
        # Convertir a Pandas para retorno
        return df_final.to_pandas()

    def _execute_reporte_cartera_snowpark(
        self, session: Any, pais: str, params: Optional[List[Any]]
    ) -> pd.DataFrame:
        # ============================================================================
        # Función         : _execute_reporte_cartera_snowpark
        # Descripción     : Implementación Snowpark de Reporte Cartera
        #                   Lee de DEV_LND._ERP_{PAIS}: RM20101, RM00101, RM40401
        # Fecha           : 2026-02-19
        # Versión         : 8.1.0
        # Conexiones      : Snowpark Session
        # Ingesta         : session (Session), pais (str), params (List[Any] con fecha_desde, fecha_hasta)
        # Devolución      : pd.DataFrame con reporte de cartera por cliente
        # Uso             : Convertido de usp_ReporteCarteraMACROS
        # ============================================================================
        
        # Validar parámetros de fecha
        if not params or len(params) < 2:
            raise ValueError("Se requieren 2 parámetros: fecha_desde, fecha_hasta")
        
        f_desde, f_hasta = params[0], params[1]
        
        # Cargar tablas con filtro de fecha  
        df_transacciones = session.table("RM20101").filter(
            F.col("DOCDATE").between(f_desde, f_hasta)
        ).filter(F.col("CURTRXAM") > 0)
        
        df_clientes = session.table("RM00101")
        df_tipos_doc = session.table("RM40401")
        
        # JOIN: RM20101 INNER JOIN RM00101 INNER JOIN RM40401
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
        
        # Seleccionar y transformar columnas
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
        
        # Guardar en CNS
        database_cns, schema_cns = get_snowflake_db_schema(pais, capa="cns")
        cns_table = f"{database_cns}.{schema_cns}.FIN_CARTERA_CNS"
        
        df_final.write.mode("overwrite").save_as_table(cns_table)
        
        # Convertir a Pandas para retorno
        return df_final.to_pandas()

    def _execute_cuenta_contraloria_snowpark(
        self, session: Any, pais: str, params: Optional[List[Any]]
    ) -> pd.DataFrame:
        # ============================================================================
        # Función         : _execute_cuenta_contraloria_snowpark
        # Descripción     : Implementación Snowpark de Cuenta Contraloría
        #                   Lee de DEV_LND._ERP_{PAIS}: uvwLOC_GL20000_GL30000, GL00100
        # Fecha           : 2026-02-19
        # Versión         : 8.1.0
        # Conexiones      : Snowpark Session
        # Ingesta         : session (Session), pais (str), params (List[Any] con fecha_desde, fecha_hasta)
        # Devolución      : pd.DataFrame con reporte de cuenta contraloría
        # Uso             : Convertido de usp_CuentaContraloriaMACROS
        # ============================================================================
        
        # Validar parámetros de fecha
        if not params or len(params) < 2:
            raise ValueError("Se requieren 2 parámetros: fecha_desde, fecha_hasta")
        
        f_desde, f_hasta = params[0], params[1]
        
        # Cargar tablas con filtro de fecha
        df_transacciones = session.table("UVWLOC_GL20000_GL30000").filter(
            F.col("TRXDATE").between(f_desde, f_hasta)
        )
        
        df_cuentas = session.table("GL00100")
        
        # INNER JOIN por ACTINDX
        df_resultado = df_transacciones.join(
            df_cuentas,
            df_transacciones["ACTINDX"] == df_cuentas["ACTINDX"],
            "inner"
        )
        
        # Seleccionar y transformar columnas con lógica CASE para SERIES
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
        
        # Guardar en CNS
        database_cns, schema_cns = get_snowflake_db_schema(pais, capa="cns")
        cns_table = f"{database_cns}.{schema_cns}.CNT_CUENTA_CONTRALORIA_CNS"
        
        df_final.write.mode("overwrite").save_as_table(cns_table)
        
        # Convertir a Pandas para retorno
        return df_final.to_pandas()

    def _execute_libro_diario_snowpark(
        self, session: Any, pais: str, params: Optional[List[Any]]
    ) -> pd.DataFrame:
        # ============================================================================
        # Función         : _execute_libro_diario_snowpark
        # Descripción     : Implementación Snowpark de Libro Diario
        #                   Lee de DEV_LND._ERP_{PAIS}: uvwLOC_GL20000_GL30000, GL00100
        # Fecha           : 2026-02-19
        # Versión         : 8.1.0
        # Conexiones      : Snowpark Session
        # Ingesta         : session (Session), pais (str), params (List[Any] con fecha_desde, fecha_hasta)
        # Devolución      : pd.DataFrame con libro diario contable
        # Uso             : Convertido de uspLOC_RptLibroDiarioMACROS
        # ============================================================================
        
        # Validar parámetros de fecha
        if not params or len(params) < 2:
            raise ValueError("Se requieren 2 parámetros: fecha_desde, fecha_hasta")
        
        f_desde, f_hasta = params[0], params[1]
        
        # Cargar tablas con filtro de fecha
        df_transacciones = session.table("UVWLOC_GL20000_GL30000").filter(
            F.col("TRXDATE").between(f_desde, f_hasta)
        )
        
        df_cuentas = session.table("GL00100")
        
        # INNER JOIN por ACTINDX
        df_resultado = df_transacciones.join(
            df_cuentas,
            df_transacciones["ACTINDX"] == df_cuentas["ACTINDX"],
            "inner"
        )
        
        # Seleccionar y transformar columnas con UPPER para textos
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
            F.col("ASIENTO"), F.col("DEX_ROW_ID")  # Ordenar por asiento y ID de fila
        )
        
        # Guardar en CNS
        database_cns, schema_cns = get_snowflake_db_schema(pais, capa="cns")
        cns_table = f"{database_cns}.{schema_cns}.CNT_LIBRO_DIARIO_CNS"
        
        df_final.write.mode("overwrite").save_as_table(cns_table)
        
        # Convertir a Pandas para retorno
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
            cur.execute(f"SHOW TABLES LIKE '{table}' IN SCHEMA {database}.{schema}")
            exists = len(cur.fetchall()) > 0
            cur.close()
            return exists
        except Exception:
            return False

    def _load_to_snowflake(
        self, df: pd.DataFrame, database: str, schema: str, table: str
    ) -> Tuple[bool, str]:
        if not self.snowflake_conn or write_pandas is None:
            return False, "Sin conexión Snowflake o write_pandas no disponible"
        if not database.strip() or not schema.strip():
            return False, "Database o schema vacío"
        try:
            df.columns = [validate_column_name(c, max_length=128) for c in df.columns]
            cur = self.snowflake_conn.cursor()
            try:
                cur.execute(f'USE SCHEMA "{database.strip()}"."{schema.strip()}"')
            except Exception as exc:
                cur.close()
                return False, f"Schema inaccesible: {database}.{schema} — {exc}"

            success, _, nrows, output = write_pandas(
                conn=self.snowflake_conn,
                df=df,
                table_name=table.strip(),
                schema=schema.strip(),
                database=database.strip(),
                overwrite=True,
                quote_identifiers=False,
                auto_create_table=True,
                parallel=4,
            )
            cur.close()
            if success:
                logger.info(f"Cargadas {nrows:,} filas → {database}.{schema}.{table}")
                return True, f"{nrows:,} filas cargadas"
            return False, f"write_pandas falló: {output}"
        except Exception as exc:
            msg = f"{type(exc).__name__}: {exc}"
            logger.error(f"Error cargando Snowflake: {msg}")
            return False, msg


# ============================================================================
# ESTILOS CSS PROFESIONALES (SKILL.MD)
# Space Grotesk · Paleta CELESTE + GRIS · Minimalismo brutal · Elegancia
# ============================================================================
PROFESSIONAL_CSS = """
<style>
/* ── Fuente ─────────────────────────────────────────────────── */
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

/* ── Variables ──────────────────────────────────────────────── */
:root {
    --primary:       #22D3EE;
    --primary-dark:  #0891B2;
    --accent:        #67E8F9;
    --accent-warm:   #A5F3FC;
    --success:       #10B981;
    --warning:       #F59E0B;
    --error:         #EF4444;
    --bg-page:       #F8FAFC;
    --bg-card:       #FFFFFF;
    --bg-surface:    #F1F5F9;
    --border:        rgba(34,211,238,0.2);
    --text-primary:  #1E293B;
    --text-muted:    #64748B;
    --font:          'Space Grotesk', sans-serif;
    --font-mono:     'JetBrains Mono', monospace;
    --radius:        12px;
    --radius-sm:     8px;
    --shadow:        0 2px 12px rgba(34,211,238,0.08);
    --glow:          0 0 20px rgba(34,211,238,0.15);
}

/* ── Reset / Base ────────────────────────────────────────────── */
html, body, [class*="css"] {
    font-family: var(--font) !important;
    color: var(--text-primary);
}

.stApp {
    background: linear-gradient(180deg, #F8FAFC 0%, #E2E8F0 100%) !important;
}

/* ── Header principal ────────────────────────────────────────── */
.sf-header {
    background: linear-gradient(135deg, #FFFFFF 0%, #F8FAFC 100%);
    border: 2px solid var(--border);
    border-radius: var(--radius);
    padding: 2rem 2.5rem 1.6rem;
    margin-bottom: 1.8rem;
    position: relative;
    overflow: hidden;
    box-shadow: 0 4px 20px rgba(34,211,238,0.1);
}
.sf-header::before {
    content: '';
    position: absolute;
    top: -40%; right: -10%;
    width: 50%; height: 250%;
    background: radial-gradient(ellipse, rgba(34,211,238,0.08) 0%, transparent 70%);
    pointer-events: none;
}
.sf-header h1 {
    font-size: 2.2rem;
    font-weight: 700;
    margin: 0 0 0.5rem;
    background: linear-gradient(90deg, #0891B2 20%, #22D3EE 80%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
    letter-spacing: -0.8px;
}
.sf-header p {
    font-size: 0.92rem;
    color: var(--text-muted);
    margin: 0;
    font-weight: 400;
    letter-spacing: 0.1px;
}
.sf-version {
    position: absolute;
    top: 1.2rem; right: 1.5rem;
    font-family: var(--font-mono);
    font-size: 0.7rem;
    color: var(--primary);
    background: rgba(34,211,238,0.1);
    border: 1px solid rgba(34,211,238,0.3);
    padding: 3px 8px;
    border-radius: 20px;
    letter-spacing: 0.5px;
}

/* ── Cards / contenedores ────────────────────────────────────── */
.sf-card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 1.4rem 1.6rem;
    margin-bottom: 1rem;
    box-shadow: 0 1px 3px rgba(34,211,238,0.08);
    transition: all 0.25s ease;
}
.sf-card:hover { 
    border-color: rgba(34,211,238,0.4); 
    box-shadow: 0 4px 12px rgba(34,211,238,0.15);
}

/* ── Status pills ────────────────────────────────────────────── */
.pill {
    display: inline-block;
    padding: 2px 10px;
    border-radius: 20px;
    font-size: 0.73rem;
    font-weight: 600;
    letter-spacing: 0.3px;
}
.pill-ok   { background: rgba(16,185,129,0.15); color: #34D399; border: 1px solid rgba(16,185,129,0.3); }
.pill-warn { background: rgba(245,158,11,0.15);  color: #FBBF24; border: 1px solid rgba(245,158,11,0.3); }
.pill-err  { background: rgba(239,68,68,0.15);   color: #F87171; border: 1px solid rgba(239,68,68,0.3); }

/* ── Indicador animado ───────────────────────────────────────── */
@keyframes pulse-dot {
    0%,100% { opacity:1; box-shadow: 0 0 0 0 rgba(16,185,129,0.5); }
    50%      { opacity:0.7; box-shadow: 0 0 0 6px rgba(16,185,129,0); }
}
.live-dot {
    display: inline-block;
    width: 8px; height: 8px;
    border-radius: 50%;
    background: var(--success);
    animation: pulse-dot 2s ease-in-out infinite;
    vertical-align: middle;
    margin-right: 6px;
}
.live-dot.off { background: var(--error); animation: none; }

/* ── Metrics override ────────────────────────────────────────── */
[data-testid="stMetric"] {
    background: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-sm);
    padding: 0.8rem 1rem;
}
[data-testid="stMetricLabel"] p {
    color: var(--text-muted) !important;
    font-size: 0.72rem !important;
    text-transform: uppercase;
    letter-spacing: 0.6px;
}
[data-testid="stMetricValue"] {
    color: var(--primary) !important;
    font-weight: 700;
}

/* ── Buttons override ────────────────────────────────────────── */
.stButton > button {
    background: linear-gradient(135deg, #0EA5E9, var(--primary)) !important;
    color: #FFFFFF !important;
    border: 1px solid rgba(34,211,238,0.2) !important;
    border-radius: var(--radius-sm) !important;
    font-family: var(--font) !important;
    font-weight: 600 !important;
    font-size: 0.82rem !important;
    letter-spacing: 0.3px;
    transition: all 0.2s ease !important;
    box-shadow: 0 2px 10px rgba(34,211,238,0.25) !important;
}
.stButton > button:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 6px 20px rgba(34,211,238,0.4) !important;
}

/* ── Selectbox / multiselect ─────────────────────────────────── */
[data-baseweb="select"] > div {
    background: var(--bg-surface) !important;
    border-color: var(--border) !important;
    border-radius: var(--radius-sm) !important;
    font-family: var(--font) !important;
}

/* ── Progress bar ────────────────────────────────────────────── */
.stProgress > div > div {
    background: linear-gradient(90deg, #0891B2, var(--primary)) !important;
    border-radius: 4px !important;
}

/* ── Sidebar ─────────────────────────────────────────────────── */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #FAFBFC 0%, #F1F5F9 100%) !important;
    border-right: 2px solid var(--border) !important;
}
[data-testid="stSidebar"] .stMarkdown p,
[data-testid="stSidebar"] caption,
[data-testid="stSidebar"] label {
    color: var(--text-primary) !important;
    font-size: 0.8rem;
}

/* ── Divider ─────────────────────────────────────────────────── */
hr { border-color: var(--border) !important; margin: 1rem 0; }

/* ── Tabs ────────────────────────────────────────────────────── */
button[data-baseweb="tab"] {
    font-family: var(--font) !important;
    font-weight: 600;
    font-size: 0.83rem;
    color: var(--text-muted) !important;
    letter-spacing: 0.3px;
}
button[data-baseweb="tab"][aria-selected="true"] {
    color: var(--primary) !important;
    border-bottom: 2px solid var(--primary) !important;
}

/* ── Dataframe ───────────────────────────────────────────────── */
[data-testid="stDataFrame"] {
    border-radius: var(--radius-sm) !important;
    border: 1px solid var(--border) !important;
    overflow: hidden;
}

/* ── Expander ────────────────────────────────────────────────── */
[data-testid="stExpander"] {
    background: var(--bg-surface);
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-sm) !important;
}

/* ── Fade-in animation ───────────────────────────────────────── */
@keyframes fadeInUp {
    from { opacity: 0; transform: translateY(12px); }
    to   { opacity: 1; transform: translateY(0); }
}
.fade-in { animation: fadeInUp 0.4s ease forwards; }

/* ── Footer ──────────────────────────────────────────────────── */
.sf-footer {
    text-align: center;
    color: var(--text-muted);
    font-size: 0.72rem;
    font-family: var(--font-mono);
    padding: 1rem 0 0.5rem;
    border-top: 1px solid var(--border);
    margin-top: 2rem;
}
</style>
"""


# ============================================================================
# COMPONENTES DE UI
# ============================================================================
def render_css() -> None:
    """Inyectar estilos CSS profesionales."""
    st.markdown(PROFESSIONAL_CSS, unsafe_allow_html=True)


def render_header() -> None:
    """Renderizar cabecera principal de la aplicación."""
    git_sha  = get_git_sha()
    st.markdown(f"""
    <div class="sf-header fade-in">
        <span class="sf-version">v8.0.0 · {git_sha}</span>
        <h1>❄ Snowflake Data Factory</h1>
        <p>Pipeline ETL local vía VPN &nbsp;·&nbsp; LND → STG → CNS &nbsp;·&nbsp;
           Normalización FASE 2 (año→ANIO) &nbsp;·&nbsp; 4 países LATAM</p>
    </div>
    """, unsafe_allow_html=True)


def render_sidebar(agent: ETLAgent) -> None:
    """Renderizar panel lateral con estado y controles de conectividad."""
    with st.sidebar:
        st.markdown(
            "<div style='text-align:center; padding: 1rem 0 0.5rem;'>"
            "<span style='font-size:2.2rem;'>❄</span><br>"
            "<span style='font-family:var(--font,sans-serif); font-weight:700; "
            "font-size:1rem; color:#0EA5E9;'>Data Factory</span>"
            "</div>",
            unsafe_allow_html=True,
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
    """Renderizar pestaña de descarga de tablas desde SQL Server a LND y STG."""
    st.markdown("### Descarga de Tablas — SQL Server → LND → STG")
    st.caption(
        "Descarga las tablas técnicas desde cada SQL Server vía VPN "
        "y las carga primero en la capa LND y luego en STG."
    )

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
        btn = st.button(
            "Descargar Tablas",
            type="primary",
            use_container_width=True,
            disabled=not paises_sel,
            key="btn_download",
        )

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

            progress = st.progress(0.0)
            status   = st.empty()
            resultados_tabla = []

            for idx, tabla in enumerate(disponibles):
                frac = idx / len(disponibles)
                progress.progress(frac)
                status.markdown(
                    f"<span style='font-family:var(--font-mono,monospace); "
                    f"font-size:0.8rem; color:#7B9EC0;'>Procesando: {tabla}</span>",
                    unsafe_allow_html=True,
                )
                result = agent.download_table(pais, tabla)

                if not result.success or result.dataframe is None:
                    st.error(f"**{tabla}**: {result.error}")
                    resultados_tabla.append({"tabla": tabla, "estado": "ERROR", "filas": 0})
                    continue

                ok_lnd, msg_lnd = agent.execute_to_lnd(pais, tabla, result.dataframe)
                if not ok_lnd:
                    st.error(f"**{tabla}** LND: {msg_lnd}")
                    resultados_tabla.append({"tabla": tabla, "estado": "LND ERROR", "filas": result.rows})
                    continue

                ok_stg, _ = agent.execute_to_stg(pais, tabla, result.dataframe)
                estado = "LND+STG" if ok_stg else "LND (STG error)"
                st.success(f"**{tabla}**: {result.rows:,} filas — {estado}")
                resultados_tabla.append({"tabla": tabla, "estado": estado, "filas": result.rows})

                with st.expander(f"Vista previa ({tabla})", expanded=False):
                    cols_preview, cols_dq = st.columns([3, 1])
                    with cols_preview:
                        st.dataframe(result.dataframe.head(10), use_container_width=True)
                    with cols_dq:
                        rpt = dq.generate_dq_report(result.dataframe)
                        st.markdown(
                            f"<div class='sf-card' style='font-size:0.78rem;'>"
                            f"{dq.summary_html(rpt)}</div>",
                            unsafe_allow_html=True,
                        )

            progress.progress(1.0)
            status.empty()

            if resultados_tabla:
                st.markdown("#### Resumen")
                df_res = pd.DataFrame(resultados_tabla)
                st.dataframe(
                    df_res.style.applymap(
                        lambda v: "color: #34D399" if "LND+STG" in str(v)
                        else ("color: #FBBF24" if "LND (" in str(v) else "color: #F87171"),
                        subset=["estado"],
                    ),
                    use_container_width=True,
                )


# ============================================================================
# TAB 2 — REPORTES (CNS)
# ============================================================================
def render_tab_reportes(agent: ETLAgent, dq: DQAgent) -> None:
    """Renderizar pestaña de ejecución de reportes sobre capa CNS."""
    st.markdown("### Reportes — Capa CNS")
    st.info(
        "Las tablas fuente deben existir en LND (ejecutar **Descarga de Tablas** primero).",
        icon="ℹ️",
    )

    col1, col2 = st.columns([2, 3])
    with col1:
        paises_sel = st.multiselect(
            "Países",
            options=list(PAISES_CONFIG.keys()),
            default=["CHILE"],
            key="rpt_paises",
        )
    with col2:
        reporte_sel = st.selectbox(
            "Reporte",
            options=list(REPORTES_CONFIG.keys()),
            key="rpt_select",
        )

    cfg    = REPORTES_CONFIG[reporte_sel]
    params = None
    
    # Checkbox para modo de ejecución (si soporta python_mode)
    modo_python = False
    if cfg.get("python_mode", False):
        st.markdown("#### ⚙️ Modo de Ejecución")
        col_mode1, col_mode2 = st.columns([1, 3])
        with col_mode1:
            modo_python = st.checkbox(
                "Usar Python (Snowpark)",
                value=False,
                key=f"modo_py_{reporte_sel}",
                help="Ejecuta el reporte usando Snowpark en Snowflake (sin VPN). Si está desmarcado, usa SQL Server vía VPN."
            )
        with col_mode2:
            if modo_python:
                st.success("🐍 **Modo Python**: Lee de `DEV_LND._ERP_{PAIS}`, escribe en `DEV_CNS_{PAIS}.FACTURACION`")
            else:
                st.info("🔌 **Modo SQL Server**: Conexión VPN directa a SQL Server")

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
            if modo_python and cfg.get("python_mode", False):
                st.caption("🐍 Ejecutando con Snowpark (sin VPN)...")
                result = agent.execute_report_snowflake(pais, reporte_sel, params)
            else:
                st.caption("🔌 Ejecutando con SQL Server (vía VPN)...")
                result = agent.execute_report(pais, reporte_sel, params)

        if not result.success or result.dataframe is None:
            st.error(f"Error: {result.error}")
            continue

        st.success(f"**{result.rows:,} filas** obtenidas")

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
        df_diag.style.applymap(color_status, subset=status_cols),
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
# PUNTO DE ENTRADA PRINCIPAL
# ============================================================================
def main() -> None:
    """Función principal: configura Streamlit, gestiona sesión y renderiza UI."""
    st.set_page_config(
        page_title="Snowflake Data Factory",
        page_icon="❄️",
        layout="wide",
        initial_sidebar_state="expanded",
    )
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

    snowflake_conn = st.session_state.get("sf_conn")
    sf_err         = st.session_state.get("sf_conn_err")

    if sf_err:
        st.warning(f"Snowflake no disponible: {sf_err} — modo SQL Server únicamente.", icon="⚠️")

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
        "Snowflake Data Factory v8.0.0-PROFESSIONAL · 2026-02-19 · "
        "GENOMMA LAB LATAM Data Platform"
        "</div>",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
