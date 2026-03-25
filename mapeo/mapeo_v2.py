# ============================================================================
# Archivo         : mapeo_v2.py
# Descripción     : Extrae esquemas de tablas desde Snowflake y genera archivos
#                   CSV individuales con información de columnas
# Autor           : AI Agent
# Fecha           : 2026-02-19
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Uso             : python mapeo_v2.py
# ============================================================================

# ============================================================================
# IMPORTACIONES
# ============================================================================

import os
import sys
import logging
from pathlib import Path
from typing import Any, Dict, List
from datetime import datetime
import pandas as pd
import snowflake.connector
from dotenv import load_dotenv

# ============================================================================
# CONFIGURACIÓN DE LOGGING
# ============================================================================

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# ============================================================================
# CARGA DE VARIABLES DE ENTORNO
# ============================================================================

load_dotenv()

# ============================================================================
# CONFIGURACIÓN DE CONEXIÓN SNOWFLAKE
# ============================================================================

SNOWFLAKE_CONFIG = {
    'account': os.getenv('SNOWFLAKE_ACCOUNT', '').strip('"'),
    'user': os.getenv('SNOWFLAKE_USER', '').strip('"'),
    'password': os.getenv('SNOWFLAKE_PASSWORD', '').strip('"'),
    'warehouse': os.getenv('SNOWFLAKE_WAREHOUSE', '').strip('"'),
    'role': os.getenv('SNOWFLAKE_ROLE', '').strip('"'),
    'database': os.getenv('SNOWFLAKE_DATABASE_CHI', '').strip('"'),
    'schema': os.getenv('SNOWFLAKE_SCHEMA_CHI', '').strip('"')
}

# ============================================================================
# CONFIGURACIÓN DE TABLAS A MAPEAR
# ============================================================================

TABLAS_A_MAPEAR = [
    "GL00100",
    "RM00101",
    "RM00106",
    "RM00201",
    "RM20101",
    "RM40401",
    "MAEGC_CFPARAMETRO",
    "MAEGC_CFCONCEPTO",
    "MAEGC_CFESTADO",
    "MAEGC_CFTIPODOCUMENTO",
    "MAEGC_INVALMACEN",
    "MAEGC_LINEA",
    "MAEGC_MARCA",
    "MAEGC_PRODUCTO",
    "MAEGC_PRODUCTOEQUIV",
    # PAUSADO: lista de precios deshabilitada temporalmente
    # "MAEGC_CFLISTAPRECIOCAB",
    # "MAEGC_CFLISTAPRECIODET",
    "MOVGC_CENCOSUDDIFERENCIAPRECIOS",
    "MOVGC_DOCUMENTOXDISTRIBUCION",
    "MOVGC_INVALMACENXLOTE",
    "MOVGC_INVAJUSTECAB",
    "MOVGC_INVAJUSTEDET",
    "MOVGC_INVAJUSTELOTEDET",
    "MOVGC_VTDOCUMENTOVTACAB",
    "MOVGC_VTDOCUMENTOVTADET",

]

# ============================================================================
# DIRECTORIO DE SALIDA
# ============================================================================

DIRECTORIO_SALIDA = Path(__file__).parent / "mapeos_tablas_v2"

# ============================================================================
# FUNCIÓN: CREAR CONEXIÓN A SNOWFLAKE
# ============================================================================

# ============================================================================
# Función         : crear_conexion_snowflake
# Descripción     : Crea y retorna una conexión activa a Snowflake
# Fecha           : 2026-02-19
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Conexiones      : Snowflake Connector Python
# Ingesta         : Ninguna (lee configuración de variables de entorno)
# Devolución      : snowflake.connector.connection.SnowflakeConnection o None
# Uso             : conn = crear_conexion_snowflake()
# ============================================================================

def crear_conexion_snowflake() -> Any:
    """
    Crea conexión a Snowflake usando credenciales de variables de entorno.
    
    Returns:
        SnowflakeConnection: Objeto de conexión activa
        
    Raises:
        Exception: Si falla la conexión o faltan credenciales
    """
    try:
        # Validar credenciales
        credenciales_faltantes = [k for k, v in SNOWFLAKE_CONFIG.items() if not v]
        if credenciales_faltantes:
            raise ValueError(f"Credenciales faltantes: {', '.join(credenciales_faltantes)}")
        
        logger.info("🔌 Iniciando conexión a Snowflake...")
        logger.info(f"   └─ Account: {SNOWFLAKE_CONFIG['account']}")
        logger.info(f"   └─ Database: {SNOWFLAKE_CONFIG['database']}")
        logger.info(f"   └─ Schema: {SNOWFLAKE_CONFIG['schema']}")
        
        # Crear conexión
        conn = snowflake.connector.connect(
            account=SNOWFLAKE_CONFIG['account'],
            user=SNOWFLAKE_CONFIG['user'],
            password=SNOWFLAKE_CONFIG['password'],
            warehouse=SNOWFLAKE_CONFIG['warehouse'],
            database=SNOWFLAKE_CONFIG['database'],
            schema=SNOWFLAKE_CONFIG['schema'],
            role=SNOWFLAKE_CONFIG['role']
        )
        
        logger.info("✅ Conexión a Snowflake establecida exitosamente")
        return conn
        
    except Exception as e:
        logger.error(f"❌ Error al conectar a Snowflake: {str(e)}")
        raise

# ============================================================================
# FUNCIÓN: OBTENER ESQUEMA DE TABLA
# ============================================================================

# ============================================================================
# Función         : obtener_esquema_tabla
# Descripción     : Consulta INFORMATION_SCHEMA de Snowflake para obtener
#                   metadatos de columnas de una tabla específica
# Fecha           : 2026-02-19
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Conexiones      : Snowflake INFORMATION_SCHEMA.COLUMNS
# Ingesta         : conn (SnowflakeConnection), tabla (str), esquema (str)
# Devolución      : pandas.DataFrame con columnas de la tabla
# Uso             : df = obtener_esquema_tabla(conn, "RM00101", "_ERP_CHI")
# ============================================================================

def obtener_esquema_tabla(conn: Any, tabla: str, esquema: str = "_ERP_CHI") -> pd.DataFrame:
    """
    Obtiene el esquema de una tabla desde Snowflake INFORMATION_SCHEMA.
    
    Args:
        conn: Conexión activa a Snowflake
        tabla: Nombre de la tabla a consultar
        esquema: Schema de la tabla (default: _ERP_CHI)
        
    Returns:
        DataFrame con información de columnas de la tabla
        
    Raises:
        Exception: Si falla la consulta
    """
    try:
        logger.info(f"📊 Consultando esquema de tabla: {esquema}.{tabla}")
        
        # Query para obtener información de columnas
        query = f"""
        SELECT 
            ORDINAL_POSITION,
            COLUMN_NAME,
            DATA_TYPE,
            CHARACTER_MAXIMUM_LENGTH,
            NUMERIC_PRECISION,
            NUMERIC_SCALE,
            IS_NULLABLE,
            COLUMN_DEFAULT,
            IS_IDENTITY,
            COMMENT
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = '{esquema}'
          AND TABLE_NAME = '{tabla}'
        ORDER BY ORDINAL_POSITION
        """
        
        # Ejecutar consulta
        cursor = conn.cursor()
        cursor.execute(query)
        
        # Obtener resultados
        columnas = [
            "POSICION",
            "NOMBRE_COLUMNA",
            "TIPO_DATO",
            "LONGITUD_MAX",
            "PRECISION_NUMERICA",
            "ESCALA_NUMERICA",
            "PERMITE_NULOS",
            "VALOR_DEFAULT",
            "ES_IDENTIDAD",
            "COMENTARIO"
        ]
        
        resultados = cursor.fetchall()
        
        if not resultados:
            logger.warning(f"⚠️  No se encontraron columnas para {esquema}.{tabla}")
            return pd.DataFrame(columns=columnas)
        
        # Crear DataFrame
        df = pd.DataFrame(resultados, columns=columnas)
        
        logger.info(f"   └─ {len(df)} columnas encontradas")
        
        return df
        
    except Exception as e:
        logger.error(f"❌ Error al obtener esquema de {tabla}: {str(e)}")
        raise
    finally:
        if cursor:
            cursor.close()

# ============================================================================
# FUNCIÓN: EXPORTAR ESQUEMA A CSV
# ============================================================================

# ============================================================================
# Función         : exportar_esquema_csv
# Descripción     : Exporta DataFrame con esquema de tabla a archivo CSV
# Fecha           : 2026-02-19
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Conexiones      : Sistema de archivos local
# Ingesta         : df (pandas.DataFrame), nombre_tabla (str), directorio (Path)
# Devolución      : Path del archivo CSV generado
# Uso             : path = exportar_esquema_csv(df, "RM00101", Path("./mapeos"))
# ============================================================================

def exportar_esquema_csv(df: pd.DataFrame, nombre_tabla: str, directorio: Path) -> Path:
    """
    Exporta el esquema de una tabla a un archivo CSV.
    
    Args:
        df: DataFrame con información de columnas
        nombre_tabla: Nombre de la tabla (se usa para el nombre del archivo)
        directorio: Directorio donde guardar el CSV
        
    Returns:
        Path del archivo CSV generado
        
    Raises:
        Exception: Si falla la exportación
    """
    try:
        # Crear directorio si no existe
        directorio.mkdir(parents=True, exist_ok=True)
        
        # Construir nombre de archivo
        nombre_archivo = f"{nombre_tabla}_v2.csv"
        ruta_completa = directorio / nombre_archivo
        
        # Exportar a CSV con encoding UTF-8-SIG (compatible con Excel)
        df.to_csv(
            ruta_completa,
            index=False,
            encoding='utf-8-sig',
            sep=',',
            quotechar='"',
            quoting=1  # QUOTE_ALL
        )
        
        logger.info(f"💾 CSV exportado: {nombre_archivo}")
        logger.info(f"   └─ Ruta: {ruta_completa}")
        
        return ruta_completa
        
    except Exception as e:
        logger.error(f"❌ Error al exportar CSV para {nombre_tabla}: {str(e)}")
        raise

# ============================================================================
# FUNCIÓN: GENERAR REPORTE RESUMEN
# ============================================================================

# ============================================================================
# Función         : generar_reporte_resumen
# Descripción     : Genera un archivo de resumen con estadísticas de procesamiento
# Fecha           : 2026-02-19
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Conexiones      : Sistema de archivos local
# Ingesta         : resultados (Dict), directorio (Path)
# Devolución      : None
# Uso             : generar_reporte_resumen({"exitosos": 10, "fallidos": 4}, Path("."))
# ============================================================================

def generar_reporte_resumen(resultados: Dict[str, List[str]], directorio: Path) -> None:
    """
    Genera un archivo de resumen con el resultado del procesamiento.
    
    Args:
        resultados: Diccionario con listas de tablas exitosas y fallidas
        directorio: Directorio donde guardar el reporte
    """
    try:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ruta_reporte = directorio / "resumen_mapeo_v2.txt"
        
        with open(ruta_reporte, 'w', encoding='utf-8') as f:
            f.write("=" * 80 + "\n")
            f.write("REPORTE DE MAPEO DE TABLAS SNOWFLAKE\n")
            f.write("=" * 80 + "\n\n")
            f.write(f"Fecha de ejecución: {timestamp}\n")
            f.write(f"Base de datos: {SNOWFLAKE_CONFIG['database']}\n")
            f.write(f"Schema: {SNOWFLAKE_CONFIG['schema']}\n\n")
            
            f.write(f"RESUMEN\n")
            f.write("-" * 80 + "\n")
            f.write(f"Total tablas procesadas: {len(TABLAS_A_MAPEAR)}\n")
            f.write(f"Exitosas: {len(resultados['exitosos'])}\n")
            f.write(f"Fallidas: {len(resultados['fallidos'])}\n\n")
            
            if resultados['exitosos']:
                f.write("TABLAS PROCESADAS EXITOSAMENTE\n")
                f.write("-" * 80 + "\n")
                for i, tabla in enumerate(resultados['exitosos'], 1):
                    f.write(f"{i:2d}. {tabla}\n")
                f.write("\n")
            
            if resultados['fallidos']:
                f.write("TABLAS CON ERRORES\n")
                f.write("-" * 80 + "\n")
                for i, tabla in enumerate(resultados['fallidos'], 1):
                    f.write(f"{i:2d}. {tabla}\n")
                f.write("\n")
            
            f.write("=" * 80 + "\n")
            f.write(f"Archivos CSV generados en: {directorio}\n")
            f.write("=" * 80 + "\n")
        
        logger.info(f"📄 Reporte resumen generado: resumen_mapeo_v2.txt")
        
    except Exception as e:
        logger.error(f"⚠️  Error al generar reporte resumen: {str(e)}")

# ============================================================================
# FUNCIÓN PRINCIPAL
# ============================================================================

# ============================================================================
# Función         : main
# Descripción     : Función principal que coordina el proceso de extracción
#                   y exportación de esquemas de tablas desde Snowflake
# Fecha           : 2026-02-19
# Versión         : 1.0.0
# Lenguaje        : Python 3.10+
# Conexiones      : Snowflake, sistema de archivos
# Ingesta         : Ninguna (lee de configuración global)
# Devolución      : int (0 = éxito, 1 = error)
# Uso             : sys.exit(main())
# ============================================================================

def main() -> int:
    """
    Función principal que ejecuta el proceso completo de mapeo de tablas.
    
    Returns:
        0 si todo fue exitoso, 1 si hubo errores
    """
    resultados = {
        'exitosos': [],
        'fallidos': []
    }
    
    conn = None
    
    try:
        logger.info("=" * 80)
        logger.info("🚀 INICIANDO MAPEO DE TABLAS SNOWFLAKE")
        logger.info("=" * 80)
        logger.info(f"📋 Tablas a procesar: {len(TABLAS_A_MAPEAR)}")
        logger.info(f"📁 Directorio de salida: {DIRECTORIO_SALIDA}")
        logger.info("=" * 80 + "\n")
        
        # Crear conexión
        conn = crear_conexion_snowflake()
        
        # Procesar cada tabla
        for i, tabla in enumerate(TABLAS_A_MAPEAR, 1):
            logger.info(f"\n{'=' * 80}")
            logger.info(f"Procesando tabla {i}/{len(TABLAS_A_MAPEAR)}: {tabla}")
            logger.info(f"{'=' * 80}")
            
            try:
                # Obtener esquema
                df_esquema = obtener_esquema_tabla(
                    conn,
                    tabla,
                    SNOWFLAKE_CONFIG['schema']
                )
                
                if df_esquema.empty:
                    logger.warning(f"⚠️  Tabla {tabla} sin columnas o no encontrada")
                    resultados['fallidos'].append(tabla)
                    continue
                
                # Exportar a CSV
                exportar_esquema_csv(df_esquema, tabla, DIRECTORIO_SALIDA)
                
                resultados['exitosos'].append(tabla)
                logger.info(f"✅ Tabla {tabla} procesada correctamente\n")
                
            except Exception as e:
                logger.error(f"❌ Error procesando tabla {tabla}: {str(e)}\n")
                resultados['fallidos'].append(tabla)
                continue
        
        # Generar reporte resumen
        generar_reporte_resumen(resultados, DIRECTORIO_SALIDA)
        
        # Mostrar resumen final
        logger.info("\n" + "=" * 80)
        logger.info("📊 RESUMEN FINAL")
        logger.info("=" * 80)
        logger.info(f"✅ Tablas procesadas exitosamente: {len(resultados['exitosos'])}")
        logger.info(f"❌ Tablas con errores: {len(resultados['fallidos'])}")
        logger.info(f"📁 Archivos CSV generados en: {DIRECTORIO_SALIDA}")
        logger.info("=" * 80 + "\n")
        
        return 0 if not resultados['fallidos'] else 1
        
    except Exception as e:
        logger.error(f"\n❌ ERROR CRÍTICO: {str(e)}")
        return 1
        
    finally:
        if conn:
            try:
                conn.close()
                logger.info("🔌 Conexión a Snowflake cerrada")
            except:
                pass

# ============================================================================
# PUNTO DE ENTRADA
# ============================================================================

if __name__ == "__main__":
    sys.exit(main())
