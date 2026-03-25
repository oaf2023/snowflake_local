# ============================================================================
# Archivo         : mapeo_tabla.py
# Descripción     : Genera CSV con esquema de tablas SQL Server (GPCPR.dbo)
# Autor           : AI Agent
# Fecha           : 2026-02-19
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Uso             : python mapeo_tabla.py
# ============================================================================
"""
Script para mapeo de esquema de tablas SQL Server.
Genera archivos CSV con nombre {TABLA}.csv con columnas y características.
"""

import os
import sys
import logging
from pathlib import Path
from urllib.parse import quote_plus
from typing import List, Dict, Any

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

# ============================================================================
# CONFIGURACIÓN DE LOGGING
# ============================================================================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

# ============================================================================
# CONFIGURACIÓN DE CONEXIÓN SQL SERVER
# ============================================================================
USERNAME = "rdgp"
PASSWORD = os.getenv("MSSQL_CHILE_PASSWORD", "P3muGP@386x")
#PASSWORD = os.getenv("MSSQL_CHILE_PASSWORD", "P3ruGP@386x")  # Usar variable de entorno
SERVER = r"IBMSQLN1\DynamicsChile"
#SERVER = r"IBMSQLN1\DynamicsPeru"
DATABASE = "GPCPR"
#DATABASE = "GPPER"
ESQUEMA = "dbo"
DRIVER = "ODBC Driver 17 for SQL Server"

# ============================================================================
# TABLAS A MAPEAR
# ============================================================================
TABLAS_TECNICAS: List[str] = [
    "MAEGC_PRODUCTO",
    "MAEGC_PRODUCTOEQUIV",
    "MOVGC_VTDOCUMENTOVTACAB",
    "MOVGC_VTDOCUMENTOVTADET",
    "MAEGC_CFPARAMETRO",         
    "MAEGC_CFESTADO",
    "MAEGC_CFTIPODOCUMENTO",
    "MAEGC_CFCONCEPTO",
    # PAUSADO: lista de precios deshabilitada temporalmente
    # "MAEGC_CFLISTAPRECIOCAB",
    # "MAEGC_CFLISTAPRECIODET",
    "MAEGC_INVALMACEN",
    "MAEGC_INVLOTE",
    "MAEGC_LINEA",
    "MAEGC_MARCA",
    "MOVGC_DOCUMENTOXDISTRIBUCION",
    "MOVGC_INVAJUSTECAB",       
    "MOVGC_INVAJUSTEDET",       
    "MOVGC_INVAJUSTELOTEDET",   
    "MOVGC_INVALMACENXLOTE",    
    "MOVGC_CENSOSUDDIFERENCIAPRECIOS",
    "GL00100",
    "GL20000",
    "UVWLOC_GL20000_GL30000",
    "RM00101",
    "RM00106",         
    "RM00201",
    "RM20101",
    "RM40401",
    "IV00101",
    "SOP30200",
    "SOP30300",
]

# ============================================================================
# DIRECTORIO DE SALIDA
# ============================================================================
OUTPUT_DIR = Path(__file__).parent / "mapeos_tablas"
OUTPUT_DIR.mkdir(exist_ok=True)


def crear_conexion_sqlserver() -> Any:
    """
    Crea conexión SQLAlchemy a SQL Server.
    
    ============================================================================
    Función         : crear_conexion_sqlserver
    Descripción     : Establece conexión a SQL Server usando SQLAlchemy con
                      pyodbc backend. Codifica credenciales en URL segura.
    Fecha           : 2026-02-19
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : SQL Server (GPCPR.dbo)
    Ingesta         : None (usa variables globales de configuración)
    Devolución      : sqlalchemy.engine.Engine
    Uso             : engine = crear_conexion_sqlserver()
    ============================================================================
    """
    try:
        # Codificar credenciales para URL
        encoded_password = quote_plus(PASSWORD)
        driver_encoded = quote_plus(DRIVER)
        
        conn_str = (
            f"mssql+pyodbc://{USERNAME}:{encoded_password}@{SERVER}/{DATABASE}"
            f"?driver={driver_encoded}"
            f"&TrustServerCertificate=yes"
            f"&Connection Timeout=30"
        )
        
        engine = create_engine(conn_str, echo=False)
        
        # Test de conexión
        with engine.connect() as conn:
            result = conn.execute(text("SELECT @@VERSION"))
            version = result.fetchone()[0]
            logger.info(f"✅ Conectado a SQL Server: {SERVER}")
            logger.info(f"   Database: {DATABASE} | Version: {version[:50]}...")
        
        return engine
    
    except SQLAlchemyError as exc:
        logger.error(f"❌ Error de conexión a SQL Server: {exc}")
        raise
    except Exception as exc:
        logger.error(f"❌ Error inesperado: {exc}")
        raise


def obtener_esquema_tabla(engine: Any, tabla: str, esquema: str = "dbo") -> pd.DataFrame:
    """
    Obtiene el esquema de una tabla desde INFORMATION_SCHEMA.COLUMNS.
    
    ============================================================================
    Función         : obtener_esquema_tabla
    Descripción     : Consulta INFORMATION_SCHEMA.COLUMNS para obtener metadatos
                      de columnas: nombre, tipo, nulabilidad, default, longitud.
    Fecha           : 2026-02-19
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : SQL Server (INFORMATION_SCHEMA)
    Ingesta         : engine (SQLAlchemy Engine), tabla (str), esquema (str)
    Devolución      : pd.DataFrame con esquema de la tabla
    Uso             : df_schema = obtener_esquema_tabla(engine, "RM00101", "dbo")
    ============================================================================
    """
    query = text("""
        SELECT 
            ORDINAL_POSITION        AS POSICION,
            COLUMN_NAME             AS NOMBRE_COLUMNA,
            DATA_TYPE               AS TIPO_DATO,
            CHARACTER_MAXIMUM_LENGTH AS LONGITUD_MAX,
            NUMERIC_PRECISION       AS PRECISION_NUMERICA,
            NUMERIC_SCALE           AS ESCALA_NUMERICA,
            IS_NULLABLE             AS PERMITE_NULOS,
            COLUMN_DEFAULT          AS VALOR_DEFAULT
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = :esquema
          AND TABLE_NAME = :tabla
        ORDER BY ORDINAL_POSITION
    """)
    
    try:
        with engine.connect() as conn:
            df = pd.read_sql(query, conn, params={"esquema": esquema, "tabla": tabla})
        
        if df.empty:
            logger.warning(f"⚠️  Tabla '{esquema}.{tabla}' no encontrada o sin columnas")
            return pd.DataFrame()
        
        # Agregar columna con nombre completo de tabla
        df.insert(0, "TABLA", f"{esquema}.{tabla}")
        
        logger.info(f"   ✓ {len(df)} columnas mapeadas")
        return df
    
    except SQLAlchemyError as exc:
        logger.error(f"❌ Error consultando esquema de '{tabla}': {exc}")
        return pd.DataFrame()


def exportar_esquema_csv(df: pd.DataFrame, tabla: str, output_dir: Path) -> bool:
    """
    Exporta DataFrame de esquema a CSV.
    
    ============================================================================
    Función         : exportar_esquema_csv
    Descripción     : Guarda esquema de tabla en CSV con codificación UTF-8-SIG
    Fecha           : 2026-02-19
    Versión         : 1.0.0
    Ingesta         : df (DataFrame), tabla (str), output_dir (Path)
    Devolución      : bool (True si exitoso)
    ============================================================================
    """
    if df.empty:
        return False
    
    try:
        # Nombre de archivo: TABLA.csv (uppercase)
        csv_path = output_dir / f"{tabla.upper()}.csv"
        
        df.to_csv(
            csv_path,
            index=False,
            encoding='utf-8-sig',  # BOM para Excel
            sep=',',
            quotechar='"',
            quoting=1  # QUOTE_MINIMAL
        )
        
        file_size = csv_path.stat().st_size / 1024  # KB
        logger.info(f"   💾 Exportado: {csv_path.name} ({file_size:.1f} KB)")
        return True
    
    except Exception as exc:
        logger.error(f"❌ Error exportando CSV para '{tabla}': {exc}")
        return False


def main() -> None:
    """
    Función principal: mapea esquema de todas las tablas técnicas.
    
    ============================================================================
    Función         : main
    Descripción     : Entry point del script. Itera sobre TABLAS_TECNICAS,
                      obtiene esquema de cada una y exporta a CSV individual.
    Fecha           : 2026-02-19
    Versión         : 1.0.0
    Lenguaje        : Python 3.10+
    Conexiones      : SQL Server (GPCPR.dbo)
    Ingesta         : None
    Devolución      : None (genera archivos CSV)
    Uso             : python mapeo_tabla.py
    ============================================================================
    """
    logger.info("=" * 80)
    logger.info("MAPEO DE ESQUEMA DE TABLAS SQL SERVER")
    logger.info("=" * 80)
    logger.info(f"📂 Directorio de salida: {OUTPUT_DIR.absolute()}")
    logger.info(f"📊 Total de tablas a mapear: {len(TABLAS_TECNICAS)}")
    logger.info("=" * 80)
    
    # Verificar contraseña
    if PASSWORD == "xxxxxxxx":
        logger.error("❌ CONTRASEÑA NO CONFIGURADA")
        logger.error("   Solución: Configurar variable de entorno MSSQL_CHILE_PASSWORD")
        logger.error("   O editar manualmente PASSWORD en el script")
        sys.exit(1)
    
    # Crear conexión
    try:
        engine = crear_conexion_sqlserver()
    except Exception:
        logger.error("❌ No se pudo establecer conexión. Abortando.")
        sys.exit(1)
    
    # Procesar cada tabla
    exitosos = 0
    fallidos = 0
    
    for idx, tabla in enumerate(TABLAS_TECNICAS, start=1):
        logger.info(f"\n[{idx}/{len(TABLAS_TECNICAS)}] Procesando tabla: {ESQUEMA}.{tabla}")
        
        # Obtener esquema
        df_schema = obtener_esquema_tabla(engine, tabla, ESQUEMA)
        
        # Exportar a CSV
        if not df_schema.empty:
            if exportar_esquema_csv(df_schema, tabla, OUTPUT_DIR):
                exitosos += 1
            else:
                fallidos += 1
        else:
            fallidos += 1
    
    # Resumen final
    logger.info("\n" + "=" * 80)
    logger.info("RESUMEN DE EJECUCIÓN")
    logger.info("=" * 80)
    logger.info(f"✅ Exitosos: {exitosos}/{len(TABLAS_TECNICAS)}")
    logger.info(f"❌ Fallidos:  {fallidos}/{len(TABLAS_TECNICAS)}")
    logger.info(f"📂 Archivos generados en: {OUTPUT_DIR.absolute()}")
    logger.info("=" * 80)
    
    # Cerrar conexión
    engine.dispose()
    logger.info("🔒 Conexión cerrada")
    
    # Exit code
    sys.exit(0 if fallidos == 0 else 1)


if __name__ == "__main__":
    main()
