# **Manejo de Errores, Reintentos y Trazabilidad (Logging)**

## **1\. Metadatos del Skill**

* **Nombre del Skill:** RESILIENCE\_AND\_LOGGING\_SYSTEM  
* **Objetivo:** Garantizar que las caídas de red, los bloqueos de base de datos o los tiempos de espera no rompan el flujo de automatización, implementando reintentos inteligentes y un registro detallado de cada acción.  
* **Componentes Core:**  
  * **Sistema de Logs:** Registro centralizado de eventos (INFO, WARNING, ERROR, CRITICAL).  
  * **Decorador de Reintentos (Retry):** Mecanismo de *backoff* exponencial que vuelve a intentar una conexión fallida antes de abortar definitivamente.

## **2\. Reglas de Trazabilidad y Reintentos**

* **Intentos Máximos:** Se configurará un estándar de 3 intentos para conexiones a SQL Server y Snowflake.  
* **Tiempos de Espera:** Si falla el intento 1, espera 2 segundos. Si falla el intento 2, espera 4 segundos, y así sucesivamente.  
* **Nomenclatura de Logs:** Los registros deben indicar siempre la marca de tiempo, el nivel de severidad, el país ({COD\_PAIS}) y la etapa del proceso que generó el evento.

---

## **3\. Script de Trazabilidad y Reintentos (Implementación)**

A continuación, el script completo listo para copiar y pegar. Este módulo es independiente y está preparado para integrarse con las funciones de extracción y carga, verificando la compatibilidad de concurrencia.

Python

"""  
Nombre: skill\_2\_antigravity\_logger\_retries.py  
Fecha: 2026-02-26  
Utilidad: Módulo de trazabilidad (logs) y sistema de reintentos (retry) para asegurar la resiliencia en conexiones a Snowflake y SQL Server.  
Conexiones/API:   
    \- logging (Estándar de Python)  
    \- snowflake.connector (Lógica simulada para integración)  
    \- pyodbc / SQLAlchemy (Lógica simulada para integración)  
Descripción de uso:   
    Proporciona un configurador de logs estructurados y un decorador de reintentos automáticos. Ejecuta validaciones de conexión hacia los entornos de CHILE, COLOMBIA, ECUADOR y PERÚ.  
Ejemplo de resultado/devolución:  
    2026-02-26 19:15:00 \- ANTIGRAVITY \- INFO \- Iniciando validación de conexiones.  
    2026-02-26 19:15:00 \- ANTIGRAVITY \- WARNING \- \[COL\] Fallo de conexión. Intento 1 de 3\. Esperando 2s...  
    2026-02-26 19:15:02 \- ANTIGRAVITY \- INFO \- \[COL\] Conexión establecida en el intento 2\.  
"""

import sys  
import time  
import logging  
import random  
from functools import wraps

\# \=============================================================================  
\# BANDERAS DE VERSIÓN Y CONCURRENCIA  
\# \=============================================================================  
\# Se verifica si la versión es superior a 3.13 para habilitar multi-hilos  
ES\_PYTHON\_SUPERIOR\_313 \= sys.version\_info \> (3, 13)

if ES\_PYTHON\_SUPERIOR\_313:  
    import concurrent.futures

\# \=============================================================================  
\# CONFIGURACIÓN DE LOGS (TRAZABILIDAD)  
\# \=============================================================================  
def configurar\_logger():  
    """Configura el logger principal del sistema Antigravity."""  
    logger \= logging.getLogger("ANTIGRAVITY")  
    logger.setLevel(logging.DEBUG)  
      
    \# Evitar duplicación de handlers si se ejecuta múltiples veces  
    if not logger.handlers:  
        consola\_handler \= logging.StreamHandler()  
        consola\_handler.setLevel(logging.DEBUG)  
          
        \# Formato: Fecha Hora \- Nombre \- Nivel \- Mensaje  
        formato \= logging.Formatter('%(asctime)s \- %(name)s \- %(levelname)s \- %(message)s', datefmt='%Y-%m-%d %H:%M:%S')  
        consola\_handler.setFormatter(formato)  
          
        logger.addHandler(consola\_handler)  
    return logger

logger \= configurar\_logger()

\# \=============================================================================  
\# DECORADOR DE REINTENTOS (RESILIENCIA)  
\# \=============================================================================  
def reintentar\_conexion(max\_intentos=3, delay\_inicial=2):  
    """  
    Decorador que reintenta la ejecución de una función si lanza una excepción.  
    Aplica un backoff exponencial (el tiempo de espera se duplica en cada fallo).  
    """  
    def decorador(func):  
        @wraps(func)  
        def wrapper(\*args, \*\*kwargs):  
            intentos \= 0  
            delay \= delay\_inicial  
              
            while intentos \< max\_intentos:  
                try:  
                    return func(\*args, \*\*kwargs)  
                except Exception as e:  
                    intentos \+= 1  
                    cod\_pais \= kwargs.get('cod\_pais', args\[0\] if args else 'GLOBAL')  
                      
                    if intentos \>= max\_intentos:  
                        logger.error(f"\[{cod\_pais}\] Operación fallida tras {max\_intentos} intentos. Error final: {str(e)}")  
                        raise \# Relanza la excepción para abortar el flujo  
                      
                    logger.warning(f"\[{cod\_pais}\] Error de conexión: {str(e)}. Intento {intentos} de {max\_intentos}. Reintentando en {delay}s...")  
                    time.sleep(delay)  
                    delay \*= 2 \# Backoff exponencial  
        return wrapper  
    return decorador

\# \=============================================================================  
\# FUNCIONES DE CONEXIÓN (CON IMPLEMENTACIÓN DE REINTENTOS)  
\# \=============================================================================  
@reintentar\_conexion(max\_intentos=3, delay\_inicial=2)  
def conectar\_sql\_server(cod\_pais):  
    """  
    Simula una conexión a SQL Server que puede fallar aleatoriamente   
    para demostrar el funcionamiento del decorador de reintentos.  
    """  
    logger.info(f"\[{cod\_pais}\] Intentando conectar a SQL Server origen...")  
      
    \# Simulador de fallo aleatorio (50% de probabilidad de fallar)  
    if random.choice(\[True, False\]):  
        raise ConnectionError("Timeout connection al servidor SQL.")  
      
    logger.info(f"\[{cod\_pais}\] Conexión a SQL Server ESTABLECIDA.")  
    return True

@reintentar\_conexion(max\_intentos=3, delay\_inicial=2)  
def conectar\_snowflake(cod\_pais):  
    """Simula una conexión a los esquemas de Snowflake."""  
    logger.info(f"\[{cod\_pais}\] Intentando conectar a la estructura Snowflake...")  
    \# Asumimos que Snowflake es más estable en esta simulación  
    time.sleep(0.5)  
    logger.info(f"\[{cod\_pais}\] Conexión a Snowflake ESTABLECIDA.")  
    return True

def validar\_entorno(cod\_pais):  
    """Función orquestadora que valida ambas conexiones para un país."""  
    try:  
        conectar\_sql\_server(cod\_pais=cod\_pais)  
        conectar\_snowflake(cod\_pais=cod\_pais)  
        logger.info(f"\[{cod\_pais}\] \*\*\* TODAS LAS CONEXIONES VALIDADAS CORRECTAMENTE \*\*\*\\n")  
    except Exception as e:  
        logger.critical(f"\[{cod\_pais}\] \*\*\* ABORTANDO PIPELINE: Sistemas no disponibles. \*\*\*\\n")

\# \=============================================================================  
\# EJECUCIÓN PRINCIPAL CON CONTROL DE CONCURRENCIA  
\# \=============================================================================  
def main():  
    logger.info(f"Iniciando SKILL\_2.MD \- Módulo de Resiliencia. Python \> 3.13: {ES\_PYTHON\_SUPERIOR\_313}")  
      
    paises\_a\_procesar \= \["CHI", "COL", "ECU", "PER"\]  
      
    if ES\_PYTHON\_SUPERIOR\_313:  
        logger.info("Modo CONCURRENTE activado. Validando conexiones en paralelo...")  
        with concurrent.futures.ThreadPoolExecutor(max\_workers=4) as executor:  
            executor.map(validar\_entorno, paises\_a\_procesar)  
    else:  
        logger.info("Modo SECUENCIAL activado. Validando conexiones una por una...")  
        for pais in paises\_a\_procesar:  
            validar\_entorno(pais)

if \_\_name\_\_ \== "\_\_main\_\_":  
    \# Fijamos una semilla aleatoria solo para que la prueba sea reproducible  
    random.seed(42)  
    main()  
