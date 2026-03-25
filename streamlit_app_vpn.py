"""
╔══════════════════════════════════════════════════════════════════════════╗
║  SNOWFLAKE DATA FACTORY - ETL COMPLETO LND → STG → CNS                   ║
║  Versión: 7.2.0-FIX-CNS-DATABASE                                         ║
║  Fecha: 2026-02-18                                                       ║
║  Estado: PRODUCCIÓN - CONEXIÓN LOCAL VÍA VPN                             ║
╚══════════════════════════════════════════════════════════════════════════╝
┌──────────────────────────────────────────────────────────────────────────┐
│ CAMBIOS RESPECTO A VERSIÓN ANTERIOR                                      │
├──────────────────────────────────────────────────────────────────────────┤
│ ✓ CNS Database: DEV_CNS_* (no PRD_CNS_*) - Según screenshot real       │
│ ✓ STG Database: DEV_STG (confirmado)                                   │
│ ✓ LND Database: DEV_LND (confirmado)                                   │
│ ✓ SIN sufijos _LND/_STG/_CNS en nombres de tabla (Req. B)              │
│ ✓ Descargas optimizadas: chunk_size=5000, timeout=600s (Req. C)        │
│ ✓ Patrón Snowpark Python para reportes (Req. D)                        │
│ ✓ AGENTS.MD Sección 7: Optimizaciones SQL obligatorias                 │
│ ✓ Manual Nomenclatura v1.1.0: Secciones 3.2, 4.2, 5.2, 9.1             │
│ ✓ Server: IBMSQLN1\\Dynamics{País} (DNS VPN - SIN HOST/PORT)           │
│ ✓ Credenciales en .env (AGENTS.MD Sección 3)                           │
│ ✓ Normalización FASE 2: año→ANIO, ñ→N (Manual 9.1)                     │
└──────────────────────────────────────────────────────────────────────────┘
"""
from __future__ import annotations
import os
import sys
import json
import uuid
import hashlib
import re
import unicodedata
import time
from datetime import datetime, timedelta, date
from typing import Optional, Dict, List, Tuple, Any
from dataclasses import dataclass, asdict
from pathlib import Path
import streamlit as st
import pandas as pd
import logging
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from dotenv import load_dotenv

# ========================================================================
# CARGA DE VARIABLES DE ENTORNO
# ========================================================================
load_dotenv()

# ========================================================================
# CONFIGURACIÓN DE LOGGING
# ========================================================================
logging.basicConfig(
    level=logging.INFO,
    format='{"timestamp": "%(asctime)s", "level": "%(levelname)s", "message": "%(message)s"}',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

# ========================================================================
# CONFIGURACIÓN DE RUTAS
# ========================================================================
BASE_DIR = Path(__file__).parent
CONFIG_DIR = BASE_DIR / "config"
ENV_FILE = BASE_DIR / ".env"

# ========================================================================
# ⚠️ CONFIGURACIÓN DE PAÍSES - DATABASE Y SCHEMA SEPARADOS ⚠️
# ========================================================================
# CORRECCIÓN CRÍTICA: CNS usa DEV_CNS_* (no PRD_CNS_*) según screenshot real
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
            "database_stg": "DEV_STG",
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
            "database_stg": "DEV_STG",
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
            "database_stg": "DEV_STG",
            "schema_lnd": "_ERP_ECU",
            "schema_stg": "GNM_ECU",
            "database_cns": "DEV_CNS_ECU",
            "schema_cns": "FACTURACION"
        }
    },
    "PERU": {
        "sql": {
            "server": r"IBMSQLN1\DynamicsPeru",
            "db": "GPPER",
            "user_env": "MSSQL_PERU_USER",
            "password_env": "MSSQL_PERU_PASSWORD"
        },
        "snowflake": {
            "database": "DEV_LND",
            "database_stg": "DEV_STG",
            "schema_lnd": "_ERP_PER",
            "schema_stg": "GNM_PER",
            "database_cns": "DEV_CNS_PER",
            "schema_cns": "FACTURACION"
        }
    }
}

# ========================================================================
# TABLAS TÉCNICAS - 14 TABLAS (SIN SUFIJOS _LND - Req. B)
# ========================================================================
TABLAS_TECNICAS = [
    "MOVGC_VTDOCUMENTOVTACAB", "MOVGC_VTDOCUMENTOVTADET", "MAEGC_PRODUCTOEQUIV",
    "RM00101", "IV00101", "SOP30200", "SOP30300", "movGC_DocumentoxDistribucion",
    "maeGC_cfEstado", "maeGC_cfTipoDocumento", "RM00201", "maeGC_cfConcepto",
    "maeGC_Producto", "maeGC_Marca"
]

# ========================================================================
# CONFIGURACIÓN DE REPORTES - 11 REPORTES (PATRÓN SNOWPARK - Req. D)
# ========================================================================
REPORTES_CONFIG = {
    '👥 Listar Clientes': {
        'sp': 'uspGC_ListarClientesMACROS',
        'sql': """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT LTRIM(RTRIM(A.CUSTNMBR)) AS 'Cod. Cliente', 
                   LTRIM(RTRIM(A.CUSTNAME)) AS 'Razón', 
                   LTRIM(RTRIM(A.ADDRESS1)) AS 'Dirección', 
                   LTRIM(RTRIM(A.COUNTRY)) AS 'Pais', 
                   LTRIM(RTRIM(A.CITY)) AS 'Ciudad', 
                   LTRIM(RTRIM(A.[STATE])) AS 'Estado',
                   LTRIM(RTRIM(A.PYMTRMID)) AS 'Crédito', 
                   LTRIM(RTRIM(A.CURNCYID)) AS 'Moneda', 
                   ISNULL(A.CRLMTAMT,0) AS 'Cupo',
                   CASE WHEN A.INACTIVE=1 THEN 'SI' ELSE 'NO' END AS 'Inactivo', 
                   A.CREATDDT AS 'Fec. Creación'
            FROM RM00101 A WITH (NOLOCK, INDEX(0))
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        'date': False,
        'target_table': 'CTE_CLIENTES',
        'required_tables': ['RM00101']
    },
    '📦 Listar Productos Detallado': {
        'sp': 'uspGC_ListarProductoDetalladoMACROS',
        'sql': """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT RTRIM(A.cProducto) AS [Cod. Atlas], 
                   RTRIM(A.dProducto) AS [LATAM - Descripción], 
                   RTRIM(B.dLinea) AS [Línea], 
                   RTRIM(C.dMarca) AS [Marca], 
                   A.cCategoria AS [Categoría],
                   (CASE WHEN A.eActivo = 1 THEN 'SI' ELSE 'NO' END) AS [Activo],
                   A.iCostoUniOrg AS [FOB]
            FROM maeGC_Producto A WITH (NOLOCK, INDEX(0))
            INNER JOIN maeGC_Linea B WITH (NOLOCK, INDEX(0)) ON B.cLinea = A.cLinea
            INNER JOIN maeGC_Marca C WITH (NOLOCK, INDEX(0)) ON C.cMarca = A.cMarca
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        'date': False,
        'target_table': 'INV_PRODUCTO_DET',
        'required_tables': ['maeGC_Producto', 'maeGC_Linea', 'maeGC_Marca']
    },
    '📊 Reporte Único de Ventas': {
        'sp': 'uspGC_RptReporteUnicoDeVentasMACROS',
        'sql': """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT cab.cSerie + '-' + CAST(cab.nCorrelativo AS VARCHAR) AS NumeroDocumento,  
                   cab.fEmision AS FechaDocumento, 
                   cab.cCliente AS CodigoCliente, 
                   cab.dCliente AS NombreCliente, 
                   det.cProductoVta AS CodigoProducto, 
                   det.nCantidad AS Cantidad, 
                   det.nTotalOrig AS PrecioExtendido,
                   det.nSubTotalOrig AS SubTotal,
                   det.nImpuestoOrig AS Impuesto
            FROM dbo.movGC_VtDocumentoVtaCab cab WITH (NOLOCK, INDEX(0)) 
            INNER JOIN dbo.movGC_VtDocumentoVtaDet det WITH (NOLOCK, INDEX(0)) 
                ON cab.cSerie = det.cSerie AND cab.nCorrelativo = det.nCorrelativo 
            WHERE cab.fEmision BETWEEN %s AND %s
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        'date': True,
        'target_table': 'VTA_REPORTE_UNICO',
        'required_tables': ['movGC_VtDocumentoVtaCab', 'movGC_VtDocumentoVtaDet']
    },
    '📋 Lista Stock por Almacén y Lote': {
        'sp': 'uspGC_ListarStockXAlmacenLoteMACROS',
        'sql': """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT RTRIM(A.cAlmacen) AS cAlmacen, 
                   RTRIM(B.cProducto) AS cProducto, 
                   B.cLote, 
                   B.fVencimiento, 
                   B.nExistencia, 
                   B.nDisponible 
            FROM maeGC_InvAlmacen A WITH (NOLOCK, INDEX(0)) 
            INNER JOIN maeGC_InvLote B WITH (NOLOCK, INDEX(0)) ON A.cAlmacen = B.cAlmacen 
            WHERE B.nExistencia > 0
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        'date': False,
        'target_table': 'INV_STOCK_ALMACEN',
        'required_tables': ['maeGC_InvAlmacen', 'maeGC_InvLote']
    },
    # PAUSADO: lista de precios deshabilitada temporalmente
    # '💰 Obtener Precio Lista': {
    #     'sp': 'uspGC_ObtenerPrecioListaMACROS',
    #     'sql': """
    #         SET NOCOUNT ON;
    #         SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
    #         SELECT RTRIM(LTRIM(B.cCliente)) AS CLIENTE,
    #                RTRIM(LTRIM(E.cProducto)) AS PRODUCTO,
    #                B.iPrecioSugerido AS PRECIO
    #         FROM [dbo].[maeGC_CfListaPrecioDet] B WITH (NOLOCK, INDEX(0))
    #         INNER JOIN maeGC_Producto E WITH (NOLOCK, INDEX(0)) ON B.cProducto = E.cProducto
    #         OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
    #     """,
    #     'date': False,
    #     'target_table': 'INV_PRECIO_LISTA',
    #     'required_tables': ['maeGC_CfListaPrecioDet', 'maeGC_Producto']
    # },
    '💵 Reporte Cartera': {
        'sp': 'usp_ReporteCarteraMACROS',
        'sql': """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT LTRIM(RTRIM(A.CUSTNMBR)) AS 'Número de cliente', 
                   LTRIM(RTRIM(A.DOCNUMBR)) AS 'Numero de documento', 
                   A.DOCDATE AS 'Fecha del documento', 
                   A.ORTRXAMT AS 'Monto Original', 
                   A.CURTRXAM AS 'Monto Actual' 
            FROM RM20101 A WITH (NOLOCK, INDEX(0)) 
            WHERE A.DOCDATE BETWEEN %s AND %s
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        'date': True,
        'target_table': 'FIN_CARTERA',
        'required_tables': ['RM20101']
    },
    '📑 Lista Documento Vta Detallada': {
        'sp': 'uspGC_ListarDocumentoVtaDetalladaMACROS',
        'sql': """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT A.cDocumentoVtaCab AS [Número Documento], 
                   A.fEmision AS [Fecha], 
                   C.cProductoVta AS [Cód. Producto], 
                   C.nUnidades AS [Unidades],
                   ISNULL(C.iSubTotAjuOrg + C.iTotImpAjuOrg, 0) AS [Total]
            FROM dbo.movGC_VtDocumentoVtaCab A WITH (NOLOCK, INDEX(0)) 
            INNER JOIN dbo.movGC_VtDocumentoVtaDet C WITH (NOLOCK, INDEX(0)) 
                ON A.cDocumentoVtaCab = C.cDocumentoVtaCab 
            WHERE A.fEmision BETWEEN %s AND %s
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        'date': True,
        'target_table': 'VTA_DOCUMENTO_DET',
        'required_tables': ['movGC_VtDocumentoVtaCab', 'movGC_VtDocumentoVtaDet']
    },
    '💲 Lista Diferencia Precios': {
        'sp': 'uspGC_ListarDiferenciaPreciosMACROS',
        'sql': """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT A.fEmision, 
                   A.cOCCliente, 
                   B.cProducto, 
                   B.nCantidad, 
                   B.iUnitario 
            FROM [dbo].[movGC_VtDocumentoVtaCab] A WITH (NOLOCK, INDEX(0)) 
            INNER JOIN [dbo].[movGC_VtDocumentoVtaDet] B WITH (NOLOCK, INDEX(0)) 
                ON A.[cDocumentoVtaCab] = B.[cDocumentoVtaCab] 
            WHERE A.[fEmision] BETWEEN %s AND %s
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        'date': True,
        'target_table': 'VTA_DIFERENCIA_PRECIOS',
        'required_tables': ['movGC_VtDocumentoVtaCab', 'movGC_VtDocumentoVtaDet']
    },
    '📊 Fill Rate por Cliente Producto': {
        'sp': 'uspGC_ListarFillRateXClienteProductoMACROS',
        'sql': """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT h.CUSTNMBR, 
                   d.ITEMNMBR, 
                   SUM(d.QUANTITY) AS PEDIDA, 
                   SUM(d.QTYTOINV) AS ENTREGADA 
            FROM SOP30200 h WITH (NOLOCK, INDEX(0)) 
            INNER JOIN SOP30300 d WITH (NOLOCK, INDEX(0)) ON h.SOPNUMBE = d.SOPNUMBE 
            WHERE h.DOCDATE BETWEEN %s AND %s 
            GROUP BY h.CUSTNMBR, d.ITEMNMBR
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        'date': True,
        'target_table': 'VTA_FILL_RATE',
        'required_tables': ['SOP30200', 'SOP30300']
    },
    '📖 Reporte Libro Diario': {
        'sp': 'uspLOC_RptLibroDiarioMACROS',
        'sql': """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT A.JRNENTRY AS [Asiento], 
                   A.REFRENCE AS [Referencia], 
                   A.TRXDATE AS [Fecha], 
                   A.DEBITAMT, 
                   A.CRDTAMNT, 
                   A.ACTNUMST AS [Cuenta]
            FROM uvwLOC_GL20000_GL30000 A WITH (NOLOCK, INDEX(0)) 
            WHERE A.TRXDATE BETWEEN %s AND %s
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        'date': True,
        'target_table': 'FIN_LIBRO_DIARIO',
        'required_tables': ['uvwLOC_GL20000_GL30000']
    },
    '🏦 Cuenta Contraloría': {
        'sp': 'usp_CuentaContraloriaMACROS',
        'sql': """
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT A.JRNENTRY AS 'Entrada de diario', 
                   A.TRXDATE AS 'Fecha Trans.', 
                   LTRIM(RTRIM(B.ACTNUMBR_1)) AS 'Numero de cuenta', 
                   A.DEBITAMT, 
                   A.CRDTAMNT 
            FROM GL20000 A WITH (NOLOCK, INDEX(0)) 
            INNER JOIN GL00100 B WITH (NOLOCK, INDEX(0)) ON A.ACTINDX = B.ACTINDX 
            WHERE A.TRXDATE BETWEEN %s AND %s
            OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
        """,
        'date': True,
        'target_table': 'FIN_CUENTA_CONTRALORIA',
        'required_tables': ['GL20000', 'GL00100']
    }
}

# ========================================================================
# CONFIGURACIÓN DE SNOWFLAKE DESDE .ENV (AGENTS.MD Sección 3)
# ========================================================================
SNOWFLAKE_CONFIG = {
    "account": os.getenv("SNOWFLAKE_ACCOUNT"),
    "user": os.getenv("SNOWFLAKE_USER"),
    "password": os.getenv("SNOWFLAKE_PASSWORD"),
    "warehouse": os.getenv("SNOWFLAKE_WAREHOUSE", "GENOMMA"),
    "role": os.getenv("SNOWFLAKE_ROLE")
}

# ========================================================================
# IMPORTACIÓN DE DEPENDENCIAS
# ========================================================================
try:
    import snowflake.connector
    from snowflake.connector.pandas_tools import write_pandas
    SNOWFLAKE_CONNECTOR_AVAILABLE = True
except ImportError:
    snowflake = None
    write_pandas = None
    SNOWFLAKE_CONNECTOR_AVAILABLE = False
    logger.warning("snowflake-connector-python no disponible")

try:
    import pymssql
    PYMSSQL_AVAILABLE = True
except ImportError:
    PYMSSQL_AVAILABLE = False
    logger.warning("pymssql no disponible")

try:
    import pyodbc
    PYODBC_AVAILABLE = True
except ImportError:
    PYODBC_AVAILABLE = False
    logger.warning("pyodbc no disponible")

# ========================================================================
# MODELOS DE DATOS (AGENTS.MD Sección 2 - Metadata)
# ========================================================================
@dataclass
class ExecutionMeta:
    execution_id: str
    timestamp: str
    pais: str
    reporte: str
    rows_processed: int
    duration_seconds: float
    success: bool
    error_message: Optional[str] = None
    git_sha: Optional[str] = None
    rules_hash: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

@dataclass
class ConnectionResult:
    success: bool
    message: str
    driver: Optional[str] = None

@dataclass
class QueryResult:
    success: bool
    dataframe: Optional[pd.DataFrame] = None
    error: Optional[str] = None
    rows: int = 0

@dataclass
class Novedad:
    novedad_id: str
    pais: str
    tipo: str
    objeto: str
    descripcion: str
    timestamp: datetime
    execution_id: str
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

# ========================================================================
# ⚠️ NORMALIZACIÓN FASE 2 - MANUAL NOMENCLATURA v1.1.0 ⚠️
# ========================================================================
def normalize_text(text: str) -> str:
    """
    Normalizar texto según Manual Nomenclatura Snowflake Sección 9.1.
    
    Reglas:
    - Eliminar acentos (á→a, é→e, í→i, ó→o, ú→u)
    - ñ/Ñ → N (EXCEPTO: año → ANIO)
    - Mayúsculas
    - Sin caracteres especiales
    """
    if not isinstance(text, str):
        text = str(text)
    if not text or text.strip() == "":
        return text
    # ✅ EXCEPCIÓN CRÍTICA: "año" → "ANIO" (no "ANO")
    text_lower = text.lower()
    if 'año' in text_lower:
        text = re.sub(r'año', 'ANIO', text, flags=re.IGNORECASE)
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(c for c in text if not unicodedata.combining(c))
    text = text.replace('ñ', 'N').replace('Ñ', 'N')
    text = text.upper()
    return text

def validate_column_name(name: str, max_length: int = 128) -> str:
    """Validar nombre de columna (Manual 9.1)."""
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
    """Validar nombre de tabla (Manual 5.2) - SIN SUFIJOS _LND/_STG/_CNS."""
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
    Validar nombre de schema (Manual 4.2).
    ⚠️ IMPORTANTE: NO eliminar underscore inicial (_ERP_CHI es válido)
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

def get_snowflake_db_schema(pais: str, capa: str = "lnd") -> Tuple[str, str]:
    """
    Obtener database y schema para un país específico.
    ✅ FIX: Database correcto según capa (AGENTS.MD Sección 2.3)
    - LND → DEV_LND
    - STG → DEV_STG
    - CNS → DEV_CNS_{PAIS}
    """
    cfg = PAISES_CONFIG.get(pais, {}).get('snowflake', {})
    
    # ✅ DATABASE SEGÚN CAPA
    if capa.lower() == "lnd":
        database = cfg.get('database', 'DEV_LND')
        schema_key = 'schema_lnd'
    elif capa.lower() == "stg":
        database = cfg.get('database_stg', 'DEV_STG')  # ✅ DEV_STG para STG
        schema_key = 'schema_stg'
    elif capa.lower() == "cns":
        database = cfg.get('database_cns', f'DEV_CNS_{pais}')  # ✅ DEV_CNS para CNS
        schema_key = 'schema_cns'
    else:
        database = cfg.get('database', 'DEV_LND')
        schema_key = f'schema_{capa.lower()}'
    
    schema = cfg.get(schema_key)
    
    if not schema:
        schema = SNOWFLAKE_CONFIG.get(f"schema_{pais.lower()}", "_ERP_CHI")
    
    if not database or not database.strip():
        raise ValueError(f"Database vacío para {pais} (capa: {capa})")
    if not schema or not schema.strip():
        raise ValueError(f"Schema vacío para {pais} (capa: {capa})")
    
    schema = validate_schema_name(schema, max_length=30)
    
    if not schema or not schema.strip():
        raise ValueError(f"Schema resultó vacío después de normalizar para {pais}")
    
    return database.strip(), schema.strip()

def get_snowflake_cns_config(pais: str) -> Tuple[str, str]:
    """Obtener database y schema para capa CNS."""
    return get_snowflake_db_schema(pais, capa="cns")

# ========================================================================
# UTILIDADES GENERALES
# ========================================================================
def get_env(key: str, default: Any = None) -> Any:
    value = os.getenv(key)
    return value if value not in (None, "") else default

def calculate_hash(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()

def export_to_csv(df: pd.DataFrame, filename: str) -> str:
    filepath = BASE_DIR / "datos" / "temporal" / f"{filename}.csv"
    filepath.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(filepath, index=False, encoding='utf-8-sig')
    logger.info(f"Exportado a CSV: {filepath}")
    return filepath

def adapt_query_params(query: str, params: Optional[List[Any]], driver: str) -> Tuple[str, Optional[tuple]]:
    if not params:
        return query, None
    if driver == "pyodbc":
        q = query.replace("%s", "?")
        return q, tuple(str(p) for p in params)
    return query, tuple(params)

# ========================================================================
# ⚠️ RESOLUCIÓN DE CREDENCIALES - DESDE .ENV ⚠️
# ========================================================================
def resolve_mssql_credentials(pais: str) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    cfg = PAISES_CONFIG.get(pais, {}).get('sql', {})
    server = cfg.get('server')
    database = cfg.get('db')
    user = get_env(cfg.get('user_env', f"MSSQL_{pais}_USER"))
    password = get_env(cfg.get('password_env', f"MSSQL_{pais}_PASSWORD"))
    if not server:
        return None, None, None, f"Falta SERVER para {pais} en configuración"
    if not user:
        return None, None, None, f"Falta USER para {pais} en .env"
    if not password:
        return None, None, None, f"Falta PASSWORD para {pais} en .env"
    return server, user, password, database

def resolve_snowflake_credentials(pais: str = "CHILE") -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    required = ["account", "user", "password"]
    missing = [k for k in required if not SNOWFLAKE_CONFIG.get(k)]
    if missing:
        return None, f"Faltan credenciales Snowflake: {', '.join(missing)}"
    try:
        database, schema = get_snowflake_db_schema(pais, capa="lnd")
    except ValueError as e:
        return None, str(e)
    return {
        "account": SNOWFLAKE_CONFIG["account"],
        "user": SNOWFLAKE_CONFIG["user"],
        "password": SNOWFLAKE_CONFIG["password"],
        "warehouse": SNOWFLAKE_CONFIG["warehouse"],
        "database": database,
        "schema": schema,
        "role": SNOWFLAKE_CONFIG["role"]
    }, None

# ========================================================================
# ⚠️ CONEXIÓN SQL SERVER - OPTIMIZADA (AGENTS.MD Sección 7) ⚠️
# ========================================================================
class ConnectionAgent:
    @staticmethod
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type(Exception),
        reraise=True
    )
    def connect_mssql(pais: str) -> Tuple[Any, str, Optional[str]]:
        """
        Conectar a SQL Server vía VPN.
        AGENTS.MD Sección 7.3: NO usar cache, cerrar siempre.
        ✅ FIX: Timeout aumentado a 600 segundos para tablas grandes
        """
        server, user, password, database = resolve_mssql_credentials(pais)
        if not all([server, user, password, database]):
            return None, "", f"Credenciales incompletas para {pais}"
        last_error = None
        # ✅ INTENTO 1: pymssql
        if PYMSSQL_AVAILABLE:
            try:
                conn = pymssql.connect(
                    server=server,
                    user=user,
                    password=password,
                    database=database,
                    login_timeout=15,
                    timeout=600,  # ✅ 600 segundos (10 minutos)
                    as_dict=False
                )
                logger.info(f"Conexión exitosa a {pais} ({server}) usando pymssql")
                return conn, "pymssql", None
            except Exception as e:
                last_error = str(e)
                logger.warning(f"pymssql falló para {pais}: {last_error}")
        # ✅ INTENTO 2: pyodbc
        if PYODBC_AVAILABLE:
            try:
                conn_str = (
                    "DRIVER={ODBC Driver 18 for SQL Server};"
                    f"SERVER={server};"
                    f"DATABASE={database};"
                    f"UID={user};PWD={password};"
                    "Encrypt=yes;"
                    "TrustServerCertificate=yes;"
                    "Connection Timeout=15;"
                    "Command Timeout=600;"  # ✅ 600 segundos
                    "ApplicationIntent=ReadOnly;"
                    "Packet Size=4096;"
                )
                conn = pyodbc.connect(conn_str, timeout=600)
                logger.info(f"Conexión exitosa a {pais} ({server}) usando pyodbc")
                return conn, "pyodbc", None
            except Exception as e:
                return None, "", f"pyodbc falló: {str(e)}"
        return None, "", f"No hay drivers disponibles. Último error pymssql: {last_error}"
    
    @staticmethod
    def connect_snowflake(pais: str = "CHILE") -> Tuple[Any, Optional[str]]:
        if not SNOWFLAKE_CONNECTOR_AVAILABLE:
            return None, "snowflake-connector-python no instalado"
        config, err = resolve_snowflake_credentials(pais)
        if err:
            return None, err
        try:
            conn = snowflake.connector.connect(**config)
            logger.info(f"Conexión exitosa a Snowflake ({pais}: {config['database']}.{config['schema']})")
            return conn, None
        except Exception as e:
            return None, f"Error conectando a Snowflake: {str(e)}"

# ========================================================================
# AGENTE DE NOVEDADES
# ========================================================================
class NovedadesAgent:
    def __init__(self, snowflake_conn: Any = None):
        self.snowflake_conn = snowflake_conn
        self.execution_id = str(uuid.uuid4())
    
    def registrar_novedad(self, pais: str, tipo: str, objeto: str, descripcion: str) -> bool:
        if not self.snowflake_conn:
            logger.error("No hay conexión a Snowflake")
            return False
        try:
            database, schema_lnd = get_snowflake_db_schema(pais, capa="lnd")
            nov_table = f"{database}.{schema_lnd}.NOV_{pais}"
            cursor = self.snowflake_conn.cursor()
            create_table_sql = f"""
            CREATE TABLE IF NOT EXISTS {nov_table} (
                NOVEDAD_ID STRING, PAIS STRING, TIPO STRING, OBJETO STRING,
                DESCRIPCION STRING, TIMESTAMP TIMESTAMP_NTZ, EXECUTION_ID STRING,
                CREATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
                CREATED_USR VARCHAR(100) DEFAULT CURRENT_USER()
            )
            """
            cursor.execute(create_table_sql)
            novedad_id = str(uuid.uuid4())
            insert_sql = f"""
            INSERT INTO {nov_table} (NOVEDAD_ID, PAIS, TIPO, OBJETO, DESCRIPCION, TIMESTAMP, EXECUTION_ID)
            VALUES (%s, %s, %s, %s, %s, CURRENT_TIMESTAMP(), %s)
            """
            cursor.execute(insert_sql, (novedad_id, pais, tipo, objeto, descripcion, self.execution_id))
            self.snowflake_conn.commit()
            cursor.close()
            logger.warning(f"Novedad registrada [{pais}]: {tipo} - {objeto}")
            return True
        except Exception as e:
            logger.error(f"Error registrando novedad: {str(e)}")
            return False
    
    def obtener_novedades(self, pais: str, start_date: datetime, end_date: datetime) -> Optional[pd.DataFrame]:
        if not self.snowflake_conn:
            return None
        try:
            database, schema_lnd = get_snowflake_db_schema(pais, capa="lnd")
            nov_table = f"{database}.{schema_lnd}.NOV_{pais}"
            query = f"SELECT * FROM {nov_table} WHERE TIMESTAMP BETWEEN %s AND %s ORDER BY TIMESTAMP DESC"
            return pd.read_sql(query, self.snowflake_conn, params=(start_date, end_date))
        except Exception as e:
            logger.error(f"Error obteniendo novedades: {str(e)}")
            return None
    
    def obtener_resumen_novedades(self, pais: str) -> Optional[pd.DataFrame]:
        if not self.snowflake_conn:
            return None
        try:
            database, schema_lnd = get_snowflake_db_schema(pais, capa="lnd")
            nov_table = f"{database}.{schema_lnd}.NOV_{pais}"
            query = f"SELECT TIPO, COUNT(*) AS TOTAL, MAX(TIMESTAMP) AS ULTIMA_OCURRENCIA FROM {nov_table} GROUP BY TIPO ORDER BY TOTAL DESC"
            return pd.read_sql(query, self.snowflake_conn)
        except Exception as e:
            logger.error(f"Error obteniendo resumen: {str(e)}")
            return None

# ========================================================================
# AGENTE ETL PRINCIPAL
# ========================================================================
class ETLAgent:
    def __init__(self, snowflake_conn: Any = None):
        self.snowflake_conn = snowflake_conn
        self.execution_id = str(uuid.uuid4())
        self.git_sha = self._get_git_sha()
        self.rules_hash = self._get_rules_hash()
        self.current_user = os.getenv("USER", "ETL_SERVICE")
        self.novedades_agent = NovedadesAgent(snowflake_conn)
    
    def _get_git_sha(self) -> str:
        try:
            import subprocess
            result = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=BASE_DIR)
            return result.stdout.strip()[:7] if result.returncode == 0 else "unknown"
        except:
            return "unknown"
    
    def _get_rules_hash(self) -> str:
        rules_str = json.dumps(REPORTES_CONFIG, sort_keys=True)
        return calculate_hash(rules_str)
    
    def test_connection(self, pais: str) -> ConnectionResult:
        try:
            conn, driver, err = ConnectionAgent.connect_mssql(pais)
            if err:
                return ConnectionResult(success=False, message=err)
            try:
                cursor = conn.cursor()
                cursor.execute("SELECT 1 AS test")
                cursor.fetchone()
                cursor.close()
                conn.close()
                return ConnectionResult(success=True, message=f"OK ({driver})", driver=driver)
            except Exception as e:
                return ConnectionResult(success=False, message=str(e))
        except Exception as e:
            return ConnectionResult(success=False, message=str(e))
    
    def test_snowflake_connection(self) -> ConnectionResult:
        conn, err = ConnectionAgent.connect_snowflake("CHILE")
        if err:
            return ConnectionResult(success=False, message=err)
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT CURRENT_VERSION()")
            cursor.fetchone()
            cursor.close()
            conn.close()
            return ConnectionResult(success=True, message="OK (Snowflake)")
        except Exception as e:
            return ConnectionResult(success=False, message=str(e))
    
    def verificar_tablas_disponibles(self, pais: str) -> Tuple[List[str], List[str]]:
        try:
            conn, driver, err = ConnectionAgent.connect_mssql(pais)
            if err:
                return [], TABLAS_TECNICAS
            cursor = conn.cursor()
            tablas_disponibles = []
            tablas_faltantes = []
            for tabla in TABLAS_TECNICAS:
                try:
                    cursor.execute(f"SELECT TOP 1 * FROM {tabla} WITH (NOLOCK)")
                    cursor.fetchone()
                    tablas_disponibles.append(tabla)
                except Exception:
                    tablas_faltantes.append(tabla)
                    self.novedades_agent.registrar_novedad(pais, "TABLA_INEXISTENTE", tabla, f"Tabla no existe en {pais}")
            cursor.close()
            conn.close()
            logger.info(f"{pais}: {len(tablas_disponibles)} disponibles, {len(tablas_faltantes)} faltantes")
            return tablas_disponibles, tablas_faltantes
        except Exception as e:
            logger.error(f"Error verificando tablas en {pais}: {str(e)}")
            return [], TABLAS_TECNICAS
    
    def verificar_tablas_en_lnd(self, pais: str) -> Dict[str, bool]:
        """Verificar qué tablas existen en Snowflake LND."""
        if not self.snowflake_conn:
            return {tabla: False for tabla in TABLAS_TECNICAS}
        try:
            database, schema_lnd = get_snowflake_db_schema(pais, capa="lnd")
            cursor = self.snowflake_conn.cursor()
            tablas_estado = {}
            for tabla in TABLAS_TECNICAS:
                table_name = validate_table_name(tabla)
                try:
                    cursor.execute(f"SHOW TABLES LIKE '{table_name}' IN SCHEMA {database}.{schema_lnd}")
                    result = cursor.fetchall()
                    tablas_estado[tabla] = len(result) > 0
                except:
                    tablas_estado[tabla] = False
            cursor.close()
            return tablas_estado
        except Exception as e:
            logger.error(f"Error verificando tablas en LND: {str(e)}")
            return {tabla: False for tabla in TABLAS_TECNICAS}
    
    def download_table(self, pais: str, table_name: str, chunk_size: int = 5000) -> QueryResult:
        """
        Descargar tabla desde SQL Server con chunking.
        ✅ AGENTS.MD 7.2: fetchmany con chunk_size=5000 para tablas grandes
        ✅ FIX: Log de progreso cada 50K filas
        """
        start_time = datetime.now()
        try:
            conn, driver, err = ConnectionAgent.connect_mssql(pais)
            if err:
                return QueryResult(success=False, error=err)
            # AGENTS.MD 7.1: Query optimizado
            query = f"""
            SET NOCOUNT ON;
            SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
            SELECT * FROM {table_name} WITH (NOLOCK, INDEX(0)) OPTION (MAXDOP 4, OPTIMIZE FOR UNKNOWN);
            """
            try:
                cursor = conn.cursor()
                cursor.execute(query)
                chunks = []
                total_rows = 0
                while True:
                    chunk = cursor.fetchmany(chunk_size)  # ✅ AGENTS.MD 7.2
                    if not chunk:
                        break
                    columns = [validate_column_name(column[0]) for column in cursor.description]
                    df_chunk = pd.DataFrame.from_records(chunk, columns=columns)
                    chunks.append(df_chunk)
                    total_rows += len(df_chunk)
                    # ✅ FIX: Log de progreso cada 50K filas
                    if total_rows % 50000 == 0:
                        logger.info(f"Progreso {table_name}: {total_rows:,} filas...")
                cursor.close()
                conn.close()
                if chunks:
                    df = pd.concat(chunks, ignore_index=True)
                    df['CREATED_AT'] = datetime.now()
                    df['CREATED_USR'] = self.current_user
                    df['UPDATED_AT'] = datetime.now()
                    df['UPDATED_USR'] = self.current_user
                    df.columns = [validate_column_name(col) for col in df.columns]
                    duration = (datetime.now() - start_time).total_seconds()
                    logger.info(f"Tabla {table_name} descargada: {total_rows} filas en {duration:.2f}s")
                    return QueryResult(success=True, dataframe=df, rows=total_rows)
                else:
                    return QueryResult(success=True, dataframe=pd.DataFrame(), rows=0)
            except Exception as e:
                try:
                    cursor.close()
                    conn.close()
                except:
                    pass
                raise e
        except Exception as e:
            error_msg = str(e)
            logger.error(f"Error descargando tabla {table_name}: {error_msg}")
            self.novedades_agent.registrar_novedad(pais, "ERROR_EJECUCION", table_name, f"Error descargando: {error_msg}")
            return QueryResult(success=False, error=error_msg)
    
    def execute_to_lnd(self, pais: str, table_name: str, df: pd.DataFrame) -> Tuple[bool, str]:
        """Cargar datos a capa LND en Snowflake (SIN SUFIJO _LND - Req. B)."""
        if not self.snowflake_conn:
            return False, "No hay conexión a Snowflake"
        try:
            database, schema_lnd = get_snowflake_db_schema(pais, capa="lnd")
            table_name_normalized = validate_table_name(table_name)  # ✅ SIN _LND
            success, msg = self._load_to_snowflake(df, database, schema_lnd, table_name_normalized)
            if success:
                logger.info(f"Datos cargados a {database}.{schema_lnd}.{table_name_normalized}")
                return True, f"✅ {table_name} cargada ({database}.{schema_lnd}.{table_name_normalized})"
            else:
                return False, f"❌ Error cargando {table_name}: {msg}"
        except Exception as e:
            error_msg = f"Excepción en LND: {str(e)}"
            logger.error(error_msg)
            return False, error_msg
    
    def execute_to_stg(self, pais: str, source_table: str, df: pd.DataFrame) -> Tuple[bool, str]:
        """
        Cargar datos a capa STG con lógica de renombrado _OLD.
        ✅ FIX: Usa DEV_STG como database (no DEV_LND)
        ✅ SIN SUFIJO _STG en nombre base (Req. B)
        """
        if not self.snowflake_conn:
            return False, "No hay conexión a Snowflake"
        try:
            # ✅ FIX: Obtener database STG correcto (DEV_STG, no DEV_LND)
            database, schema_stg = get_snowflake_db_schema(pais, capa="stg")
            stg_table = f"{validate_table_name(source_table)}_S"  # ✅ Solo _S
            stg_table_old = f"{validate_table_name(source_table)}_S_OLD"
            
            # ✅ PASO 1: Verificar si tabla STG existe
            table_exists = self._check_table_exists(database, schema_stg, stg_table)
            
            if table_exists:
                # ✅ PASO 2: Verificar si _OLD ya existe
                old_exists = self._check_table_exists(database, schema_stg, stg_table_old)
                
                if old_exists:
                    # ✅ PASO 3: Borrar _OLD existente
                    try:
                        cursor = self.snowflake_conn.cursor()
                        cursor.execute(f"DROP TABLE IF EXISTS {database}.{schema_stg}.{stg_table_old}")
                        self.snowflake_conn.commit()
                        cursor.close()
                        logger.info(f"Tabla antigua borrada: {database}.{schema_stg}.{stg_table_old}")
                    except Exception as e:
                        logger.warning(f"No se pudo borrar {stg_table_old}: {str(e)}")
                
                # ✅ PASO 4: Renombrar tabla actual a _OLD
                try:
                    cursor = self.snowflake_conn.cursor()
                    cursor.execute(f"ALTER TABLE {database}.{schema_stg}.{stg_table} RENAME TO {stg_table_old}")
                    self.snowflake_conn.commit()
                    cursor.close()
                    logger.info(f"Tabla renombrada a: {database}.{schema_stg}.{stg_table_old}")
                except Exception as e:
                    logger.error(f"No se pudo renombrar {stg_table}: {str(e)}")
                    return False, f"No se pudo renombrar {stg_table}: {str(e)}"
            
            # ✅ PASO 5: Cargar nueva tabla
            success, msg = self._load_to_snowflake(df, database, schema_stg, stg_table)
            
            if success:
                logger.info(f"Datos cargados a {database}.{schema_stg}.{stg_table}")
                return True, f"✅ {source_table} cargada a STG ({database}.{schema_stg}.{stg_table})"
            else:
                return False, f"❌ Error cargando {source_table} a STG: {msg}"
        except Exception as e:
            return False, f"Error en STG: {str(e)}"
    
    def execute_report(self, pais: str, report_name: str, params: Optional[List[Any]] = None) -> QueryResult:
        """
        Ejecutar reporte con SQL directo (patrón Snowpark Python - Req. D).
        ✅ VALIDAR TABLAS LND EXISTEN antes de ejecutar
        """
        start_time = datetime.now()
        try:
            report_config = REPORTES_CONFIG[report_name]
            required_tables = report_config.get('required_tables', [])
            
            # ✅ VALIDAR TABLAS LND EXISTEN
            tablas_lnd = self.verificar_tablas_en_lnd(pais)
            tablas_faltantes = [t for t in required_tables if not tablas_lnd.get(t, False)]
            
            if tablas_faltantes:
                error_msg = f"Tablas requeridas no existen en LND: {', '.join(tablas_faltantes)}"
                for tabla in tablas_faltantes:
                    self.novedades_agent.registrar_novedad(pais, "TABLA_LND_INEXISTENTE", tabla, f"Requerida para {report_name}")
                return QueryResult(success=False, error=error_msg)
            
            df, err = self._execute_query_python(pais, report_config, params)
            if err:
                return QueryResult(success=False, error=err)
            
            duration = (datetime.now() - start_time).total_seconds()
            logger.info(f"Reporte {report_name}: {len(df)} filas en {duration:.2f}s")
            return QueryResult(success=True, dataframe=df, rows=len(df))
        except Exception as e:
            error_msg = str(e)
            logger.error(f"Error ejecutando reporte {report_name}: {error_msg}")
            self.novedades_agent.registrar_novedad(pais, "ERROR_EJECUCION", report_name, error_msg)
            return QueryResult(success=False, error=error_msg)
    
    def _execute_query_python(self, pais: str, report_config: Dict[str, Any], params: Optional[List[Any]]) -> Tuple[Optional[pd.DataFrame], Optional[str]]:
        try:
            conn, driver, err = ConnectionAgent.connect_mssql(pais)
            if err:
                return None, err
            query = report_config.get('sql', '')
            adapted_query, adapted_params = adapt_query_params(query, params, driver)
            try:
                df = pd.read_sql(adapted_query, conn, params=adapted_params) if adapted_params else pd.read_sql(adapted_query, conn)
                conn.close()
                return df, None
            except Exception as e:
                try:
                    conn.close()
                except:
                    pass
                return None, str(e)
        except Exception as e:
            return None, str(e)
    
    def _check_table_exists(self, database: str, schema: str, table_name: str) -> bool:
        if not self.snowflake_conn:
            return False
        try:
            cursor = self.snowflake_conn.cursor()
            cursor.execute(f"SHOW TABLES LIKE '{table_name}' IN SCHEMA {database}.{schema}")
            result = cursor.fetchall()
            cursor.close()
            return len(result) > 0
        except:
            return False
    
    def _load_to_snowflake(self, df: pd.DataFrame, database: str, schema: str, table: str) -> Tuple[bool, str]:
        """
        Cargar DataFrame a Snowflake usando write_pandas.
        ✅ FIX: Validar schema NO vacío antes de ejecutar
        ✅ FIX: Usar comillas dobles para schemas con underscore inicial
        """
        if not self.snowflake_conn or not write_pandas:
            return False, "No hay conexión a Snowflake o write_pandas no disponible"
        # ✅ VALIDACIÓN 1: Database y schema NO vacíos
        if not database or not database.strip():
            return False, "Database vacío o inválido"
        if not schema or not schema.strip():
            return False, "Schema vacío o inválido"
        database = database.strip()
        schema = schema.strip()
        table = table.strip()
        try:
            # ✅ NORMALIZACIÓN FASE 2 DE COLUMNAS
            df.columns = [validate_column_name(col, max_length=128) for col in df.columns]
            # ✅ VALIDACIÓN 2: Verificar schema existe antes de cargar
            cursor = self.snowflake_conn.cursor()
            try:
                # ✅ FIX: Usar comillas dobles para schemas con underscore inicial
                cursor.execute(f'USE SCHEMA "{database}"."{schema}"')
            except Exception as e:
                cursor.close()
                return False, f"Schema no existe o sin permisos: {database}.{schema} - {str(e)}"
            # ✅ CARGAR DATOS
            success, nchunks, nrows, output = write_pandas(
                conn=self.snowflake_conn,
                df=df,
                table_name=table,
                schema=schema,
                database=database,
                overwrite=True,
                quote_identifiers=False,
                auto_create_table=True,
                parallel=4
            )
            cursor.close()
            if success:
                logger.info(f"Cargadas {nrows} filas a {database}.{schema}.{table}")
                return True, f"✅ {nrows} filas cargadas"
            else:
                return False, f"write_pandas falló: {output}"
        except Exception as e:
            error_msg = f"Error cargando a Snowflake: {type(e).__name__} - {str(e)}"
            logger.error(error_msg)
            return False, error_msg
    
    def test_snowflake_permissions(self) -> Tuple[bool, str]:
        if not self.snowflake_conn:
            return False, "No hay conexión a Snowflake"
        try:
            cursor = self.snowflake_conn.cursor()
            cursor.execute("SELECT CURRENT_ROLE()")
            role = cursor.fetchone()[0]
            cursor.execute("SELECT CURRENT_DATABASE()")
            database = cursor.fetchone()[0]
            cursor.execute("SELECT CURRENT_SCHEMA()")
            schema = cursor.fetchone()[0]
            test_table = f"TEMP_TEST_{uuid.uuid4().hex[:8]}"
            try:
                cursor.execute(f"CREATE TEMP TABLE {test_table} (test_col STRING)")
                cursor.execute(f"DROP TABLE {test_table}")
                can_create = True
            except:
                can_create = False
            cursor.close()
            if can_create:
                return True, f"✅ Role: {role} | DB: {database} | Schema: {schema}"
            else:
                return False, f"❌ Sin permisos CREATE TABLE. Role: {role}"
        except Exception as e:
            return False, f"Error verificando permisos: {str(e)}"
    
    def verificar_snowflake_schema(self, pais: str, capa: str = "lnd") -> Tuple[bool, str]:
        if not self.snowflake_conn:
            return False, "No hay conexión a Snowflake"
        try:
            database, schema = get_snowflake_db_schema(pais, capa=capa)
            cursor = self.snowflake_conn.cursor()
            cursor.execute(f"SELECT COUNT(*) FROM {database}.INFORMATION_SCHEMA.SCHEMATA WHERE SCHEMA_NAME = '{schema}'")
            result = cursor.fetchone()
            cursor.close()
            if result and result[0] > 0:
                return True, f"Schema {database}.{schema} existe"
            else:
                return False, f"Schema {database}.{schema} NO existe"
        except Exception as e:
            return False, f"Error verificando schema: {str(e)}"

# ========================================================================
# AGENTE DE CALIDAD DE DATOS
# ========================================================================
class DQAgent:
    @staticmethod
    def generate_dq_report(df: pd.DataFrame) -> Dict[str, Any]:
        report = {'total_filas': len(df), 'total_columnas': len(df.columns), 'columnas': {}}
        for col in df.columns:
            col_report = {
                'tipo': str(df[col].dtype),
                'nulos': int(df[col].isnull().sum()),
                'nulos_pct': round((df[col].isnull().sum() / len(df)) * 100, 2) if len(df) > 0 else 0,
                'unicos': int(df[col].nunique()),
                'ejemplo': str(df[col].iloc[0]) if len(df) > 0 else None
            }
            report['columnas'][col] = col_report
        return report

# ========================================================================
# INTERFAZ DE USUARIO (STREAMLIT)
# ========================================================================
def render_header():
    st.markdown("""
    <style>
    .main-header {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 2rem;
        border-radius: 10px;
        color: white;
        margin-bottom: 2rem;
    }
    </style>
    """, unsafe_allow_html=True)
    st.markdown("""
    <div class="main-header">
        <h1>❄️ Snowflake Data Factory - VPN Local</h1>
        <p style="font-size: 1.1rem; opacity: 0.9;">
            ETL Optimizado LND → STG → CNS con Normalización FASE 2 (año→ANIO)
        </p>
    </div>
    """, unsafe_allow_html=True)

def render_sidebar(agent: ETLAgent):
    with st.sidebar:
        st.image("https://cdn.snowflake.com/brand/logo.svg", width=150)
        st.markdown("---")
        st.subheader("📡 Entorno")
        st.caption(f"**Runtime:** Local (VPN)")
        st.caption(f"**Server SQL:** IBMSQLN1\\\\Dynamics{{País}}")
        st.caption(f"**Drivers:** pymssql={PYMSSQL_AVAILABLE} | pyodbc={PYODBC_AVAILABLE}")
        st.caption(f"**Snowflake:** {SNOWFLAKE_CONNECTOR_AVAILABLE}")
        st.markdown("---")
        st.subheader("🔌 Conectividad")
        if st.button("🔄 Test Snowflake", use_container_width=True):
            with st.spinner("Probando..."):
                result = agent.test_snowflake_connection()
                st.success(f"🟢 {result.message}") if result.success else st.error(f"🔴 {result.message}")
        if st.button("🔍 Test Permisos", use_container_width=True):
            with st.spinner("Verificando..."):
                success, message = agent.test_snowflake_permissions()
                st.success(f"🟢 {message}") if success else st.error(f"🔴 {message}")
        if st.button("🔍 Verificar Schema STG", use_container_width=True):
            with st.spinner("Verificando..."):
                success, message = agent.verificar_snowflake_schema("CHILE", capa="stg")
                st.success(f"🟢 {message}") if success else st.error(f"🔴 {message}")
        if st.button("🔄 Test Todos SQL", use_container_width=True):
            with st.spinner("Probando..."):
                results = []
                for pais in PAISES_CONFIG.keys():
                    result = agent.test_connection(pais)
                    status = "🟢" if result.success else "🔴"
                    results.append(f"{status} **{pais}**: {result.message}")
                st.success("\n\n".join(results))
        st.markdown("---")
        st.subheader("📊 Estadísticas")
        st.metric("Tablas", len(TABLAS_TECNICAS))
        st.metric("Reportes", len(REPORTES_CONFIG))
        st.metric("Países", len(PAISES_CONFIG))

def render_download_tables(agent: ETLAgent, dq_agent: DQAgent, novedades_agent: NovedadesAgent):
    st.subheader("📥 Descarga de Tablas desde SQL Server")
    col1, col2 = st.columns([2, 1])
    with col1:
        paises_sel = st.multiselect("🌎 Países", options=list(PAISES_CONFIG.keys()), default=["CHILE"])
    with col2:
        st.markdown("<br>", unsafe_allow_html=True)
        btn_download = st.button("⬇️ Descargar Tablas", type="primary", use_container_width=True, disabled=len(paises_sel) == 0)
    if btn_download:
        for pais in paises_sel:
            with st.expander(f"🌎 {pais} - Progreso", expanded=True):
                with st.spinner(f"Verificando tablas..."):
                    tablas_disponibles, tablas_faltantes = agent.verificar_tablas_disponibles(pais)
                st.info(f"✅ **{len(tablas_disponibles)}** disponibles | ⚠️ **{len(tablas_faltantes)}** faltantes")
                if tablas_faltantes:
                    with st.expander("⚠️ Tablas Faltantes", expanded=False):
                        for tabla in tablas_faltantes:
                            st.warning(f"❌ {tabla}")
                progress_bar = st.progress(0)
                status_text = st.empty()
                for idx, table_name in enumerate(tablas_disponibles):
                    progress = (idx) / len(tablas_disponibles)
                    progress_bar.progress(progress)
                    status_text.text(f"Descargando {table_name}...")
                    with st.spinner(f"Descargando {table_name}..."):
                        result = agent.download_table(pais, table_name)
                    if result.success and result.dataframe is not None:
                        success_lnd, msg_lnd = agent.execute_to_lnd(pais, table_name, result.dataframe)
                        if success_lnd:
                            success_stg, msg_stg = agent.execute_to_stg(pais, table_name, result.dataframe)
                            if success_stg:
                                st.success(f"✅ {table_name}: {result.rows:,} filas (LND + STG)")
                            else:
                                st.warning(f"⚠️ {table_name}: LND OK, STG falló: {msg_stg}")
                            with st.expander(f"👀 Vista Previa", expanded=False):
                                st.dataframe(result.dataframe.head(10), use_container_width=True)
                            with st.expander(f"📊 Calidad de Datos", expanded=False):
                                dq_report = dq_agent.generate_dq_report(result.dataframe)
                                st.json(dq_report)
                        else:
                            st.error(f"❌ {table_name}: {msg_lnd}")
                    else:
                        st.error(f"❌ {table_name}: {result.error}")
                progress_bar.progress(1.0)
                status_text.text("✅ Completado")
                with st.expander("📋 Resumen Novedades", expanded=True):
                    resumen = novedades_agent.obtener_resumen_novedades(pais)
                    if resumen is not None and not resumen.empty:
                        st.dataframe(resumen, use_container_width=True)
                    else:
                        st.info("No hay novedades")
                st.balloons()

def render_reports(agent: ETLAgent, dq_agent: DQAgent):
    st.subheader("📈 Reportes (CNS Layer)")
    st.info("⚠️ **Requisito:** Las tablas fuente deben existir en LND para habilitar reportes.")
    col1, col2, col3 = st.columns([2, 2, 1])
    with col1:
        paises_sel = st.multiselect("🌎 Países", options=list(PAISES_CONFIG.keys()), default=["CHILE"], key="report_paises")
    with col2:
        reporte_sel = st.selectbox("📋 Reporte", options=list(REPORTES_CONFIG.keys()))
    report_config = REPORTES_CONFIG[reporte_sel]
    params = None
    if report_config.get('date', False):
        st.markdown("### 📅 Parámetros de Fecha")
        col_f1, col_f2 = st.columns(2)
        with col_f1:
            f_ini = st.date_input("📅 Fecha Inicio", value=date.today() - timedelta(days=365), key=f"fecha_ini_{reporte_sel}")
        with col_f2:
            f_fin = st.date_input("📅 Fecha Fin", value=date.today(), key=f"fecha_fin_{reporte_sel}")
        params = [f_ini.strftime("%Y-%m-%d"), f_fin.strftime("%Y-%m-%d")]
        st.info(f"Rango: {f_ini} → {f_fin}")
    with col3:
        st.markdown("<br>", unsafe_allow_html=True)
        btn_execute = st.button("▶️ Ejecutar", type="primary", use_container_width=True, disabled=len(paises_sel) == 0)
    if btn_execute:
        for pais in paises_sel:
            with st.container():
                st.markdown(f"### 🌎 {pais}")
                tablas_lnd = agent.verificar_tablas_en_lnd(pais)
                required_tables = report_config.get('required_tables', [])
                tablas_faltantes = [t for t in required_tables if not tablas_lnd.get(t, False)]
                if tablas_faltantes:
                    st.error(f"❌ Tablas requeridas no existen en LND: {', '.join(tablas_faltantes)}")
                    st.info("**Solución:** Ejecutar descarga de tablas primero (Tab 1)")
                    continue
                with st.spinner(f"Ejecutando {reporte_sel}..."):
                    result = agent.execute_report(pais, reporte_sel, params)
                if result.success and result.dataframe is not None:
                    st.success(f"✅ **{result.rows:,} filas**")
                    with st.expander(f"👀 Vista Previa", expanded=True):
                        st.dataframe(result.dataframe.head(50), use_container_width=True)
                    with st.expander("📊 Calidad de Datos", expanded=False):
                        dq_report = dq_agent.generate_dq_report(result.dataframe)
                        st.json(dq_report)
                else:
                    st.error(f"❌ Error: {result.error}")

def main():
    st.set_page_config(page_title="Snowflake Data Factory - VPN Local", page_icon="❄️", layout="wide", initial_sidebar_state="expanded")
    render_header()
    snowflake_conn = None
    if SNOWFLAKE_CONNECTOR_AVAILABLE:
        snowflake_conn, err = ConnectionAgent.connect_snowflake("CHILE")
        if err:
            st.error(f"❌ Error Snowflake: {err}")
            st.warning("Modo limitado (solo SQL Server)")
    agent = ETLAgent(snowflake_conn)
    dq_agent = DQAgent()
    novedades_agent = NovedadesAgent(snowflake_conn)
    render_sidebar(agent)
    tab1, tab2, tab3 = st.tabs(["📥 Descarga de Tablas (LND+STG)", "📈 Reportes (CNS)", "📋 Novedades"])
    with tab1:
        render_download_tables(agent, dq_agent, novedades_agent)
    with tab2:
        render_reports(agent, dq_agent)
    with tab3:
        st.subheader("📋 Auditoría de Novedades")
        pais_sel = st.selectbox("🌎 País", list(PAISES_CONFIG.keys()))
        if st.button("📊 Mostrar Novedades", use_container_width=True):
            with st.spinner("Cargando..."):
                resumen = novedades_agent.obtener_resumen_novedades(pais_sel)
                novedades = novedades_agent.obtener_novedades(pais_sel, datetime.now() - timedelta(days=30), datetime.now())
            if resumen is not None and not resumen.empty:
                st.subheader("📊 Resumen por Tipo")
                st.dataframe(resumen, use_container_width=True)
            if novedades is not None and not novedades.empty:
                st.subheader("📋 Detalle (Últimos 30 días)")
                st.dataframe(novedades, use_container_width=True)
            else:
                st.info("No hay novedades")
    st.markdown("---")
    st.caption("**Snowflake Data Factory v7.2.0-FIX-CNS-DATABASE** | 2026-02-18")
    if snowflake_conn:
        try:
            snowflake_conn.close()
        except:
            pass

if __name__ == "__main__":
    main()