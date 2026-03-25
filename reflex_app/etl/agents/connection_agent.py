"""
============================================================================
Archivo         : connection_agent.py
Descripción     : Agente de conexiones a SQL Server y Snowflake
Autor           : AI Agent / Oscar Fontana
Fecha           : 2026-02-19
Versión         : 1.0.0
Lenguaje        : Python 3.11
Uso             : from etl.agents.connection_agent import ConnectionAgent
Conexiones      : Requiere configuración en .env y config.py
============================================================================
"""

import os
import logging
from typing import Any, Optional, Tuple, Dict
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from ..config import PAISES_CONFIG, SNOWFLAKE_CONFIG
from ..utils.helpers import get_env
from ..utils.validators import get_snowflake_db_schema

# Logging
logger = logging.getLogger(__name__)

# Verificar disponibilidad de drivers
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

try:
    import snowflake.connector
    SNOWFLAKE_CONNECTOR_AVAILABLE = True
except ImportError:
    SNOWFLAKE_CONNECTOR_AVAILABLE = False
    logger.warning("snowflake-connector-python no disponible")


class ConnectionAgent:
    """
    Agente de conexiones a bases de datos SQL Server y Snowflake.
    
    Versión     : 1.0.0
    Fecha       : 2026-02-19
    """
    
    @staticmethod
    def resolve_mssql_credentials(pais: str) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
        """
        Resolver credenciales de SQL Server desde configuración y .env.
        
        Versión     : 1.0.0
        Fecha       : 2026-02-19
        Ingesta     : pais (str) - País del cual obtener credenciales
        Devolución  : Tuple[server, user, password, database] o error
        """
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
    
    @staticmethod
    def resolve_snowflake_credentials(pais: str = "CHILE") -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        """
        Resolver credenciales de Snowflake desde configuración y .env.
        
        Versión     : 1.0.0
        Fecha       : 2026-02-19
        Ingesta     : pais (str) - País del cual obtener database/schema
        Devolución  : Tuple[config_dict, error] - Configuración o mensaje de error
        """
        required = ["account", "user", "password"]
        missing = [k for k in required if not SNOWFLAKE_CONFIG.get(k)]
        if missing:
            return None, f"Faltan credenciales Snowflake: {', '.join(missing)}"
        
        try:
            database, schema = get_snowflake_db_schema(PAISES_CONFIG, pais, capa="lnd")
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
    
    @staticmethod
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type(Exception),
        reraise=True
    )
    def connect_mssql(pais: str) -> Tuple[Any, str, Optional[str]]:
        """
        Conectar a SQL Server vía VPN con reintentos automáticos.
        
        Versión     : 1.0.0
        Fecha       : 2026-02-19
        Ingesta     : pais (str) - País al cual conectar
        Devolución  : Tuple[connection, driver, error] - Conexión exitosa o error
        Conexiones  : SQL Server (pymssql o pyodbc)
        """
        server, user, password, database = ConnectionAgent.resolve_mssql_credentials(pais)
        
        if not all([server, user, password, database]):
            return None, "", f"Credenciales incompletas para {pais}"
        
        last_error = None
        
        # Intentar con pymssql primero
        if PYMSSQL_AVAILABLE:
            try:
                conn = pymssql.connect(
                    server=server,
                    user=user,
                    password=password,
                    database=database,
                    login_timeout=15,
                    timeout=300,
                    as_dict=False
                )
                logger.info(f"✅ Conexión exitosa a {pais} ({server}) usando pymssql")
                return conn, "pymssql", None
            except Exception as e:
                last_error = str(e)
                logger.warning(f"⚠️ pymssql falló para {pais}: {last_error}")
        
        # Intentar con pyodbc si pymssql falla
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
                    "ApplicationIntent=ReadOnly;"
                    "Packet Size=4096;"
                )
                conn = pyodbc.connect(conn_str, timeout=300)
                logger.info(f"✅ Conexión exitosa a {pais} ({server}) usando pyodbc")
                return conn, "pyodbc", None
            except Exception as e:
                return None, "", f"pyodbc falló: {str(e)}"
        
        return None, "", f"No hay drivers disponibles. Último error: {last_error}"
    
    @staticmethod
    def connect_snowflake(pais: str = "CHILE") -> Tuple[Any, Optional[str]]:
        """
        Conectar a Snowflake.
        
        Versión     : 1.0.0
        Fecha       : 2026-02-19
        Ingesta     : pais (str) - País del cual obtener database/schema
        Devolución  : Tuple[connection, error] - Conexión exitosa o error
        Conexiones  : Snowflake
        """
        if not SNOWFLAKE_CONNECTOR_AVAILABLE:
            return None, "snowflake-connector-python no instalado"
        
        config, err = ConnectionAgent.resolve_snowflake_credentials(pais)
        if err:
            return None, err
        
        try:
            conn = snowflake.connector.connect(**config)
            logger.info(f"✅ Conexión exitosa a Snowflake ({pais}: {config['database']}.{config['schema']})")
            return conn, None
        except Exception as e:
            error_msg = f"Error conectando a Snowflake: {str(e)}"
            logger.error(f"❌ {error_msg}")
            return None, error_msg
    
    @staticmethod
    def test_connection_mssql(pais: str) -> Tuple[bool, str]:
        """
        Probar conexión a SQL Server.
        
        Versión     : 1.0.0
        Fecha       : 2026-02-19
        Ingesta     : pais (str)
        Devolución  : Tuple[success, message]
        """
        conn, driver, error = ConnectionAgent.connect_mssql(pais)
        if conn:
            try:
                conn.close()
            except:
                pass
            return True, f"Conexión exitosa usando {driver}"
        return False, error or "Error desconocido"
    
    @staticmethod
    def test_connection_snowflake(pais: str = "CHILE") -> Tuple[bool, str]:
        """
        Probar conexión a Snowflake.
        
        Versión     : 1.0.0
        Fecha       : 2026-02-19
        Ingesta     : pais (str)
        Devolución  : Tuple[success, message]
        """
        conn, error = ConnectionAgent.connect_snowflake(pais)
        if conn:
            try:
                conn.close()
            except:
                pass
            return True, "Conexión exitosa a Snowflake"
        return False, error or "Error desconocido"
