# **Ejecución, Monitoreo y Recolección de Reportes (Stored Procedures)**

## **1\. Metadatos del Skill**

* **Nombre del Skill:** SP\_EXECUTION\_AND\_REPORTING  
* **Objetivo:** Automatizar la llamada a los *Stored Procedures* dentro del esquema de Consumo (DEV\_CNS\_{COD\_PAIS}.FACTURACION) una vez que la data histórica ha sido actualizada y validada, para generar las tablas de reportes finales.  
* **Componentes Core:**  
  * **Motor de Ejecución:** Llama dinámicamente a los SPs definidos por país.  
  * **Monitor de Rendimiento:** Registra el tiempo de ejecución de cada procedimiento para detectar cuellos de botella.  
  * **Recolector de Resultados:** Captura el mensaje de salida o la cantidad de filas afectadas devueltas por el SP en Snowflake para auditoría.

## **2\. Reglas de Negocio Definidas**

1. **Dependencia:** Los SPs solo deben ejecutarse si las etapas previas (LND, STG, y actualización del histórico en CNS) finalizaron correctamente.  
2. **Nomenclatura:** Se asume que los SPs tienen un prefijo estándar, por ejemplo: SP\_GENERAR\_REPORTE\_FACTURACION().  
3. **Manejo de Tiempos:** Se debe registrar el tiempo exacto que toma cada SP. Si un SP supera un umbral crítico (ej. 5 minutos), el sistema debe emitir una alerta de rendimiento (Warning).

---

## **3\. Script de Automatización (Implementación)**

El siguiente script en Python orquesta la ejecución concurrente de los *Stored Procedures* en Snowflake, capturando sus respuestas y midiendo el tiempo de ejecución.

Python

"""  
Nombre: skill\_4\_antigravity\_sp\_reports.py  
Fecha: 2026-02-26  
Utilidad: Automatizar la ejecución concurrente de Stored Procedures en el esquema de Consumo de Snowflake, monitorear tiempos de ejecución y registrar los resultados de los reportes.  
Conexiones/API:   
    \- snowflake.connector (Lógica simulada para la ejecución de comandos CALL en BD).  
Descripción de uso:   
    El script itera sobre la lista de países configurados, se conecta a su respectivo esquema DEV\_CNS\_{COD\_PAIS}.FACTURACION y ejecuta sentencias 'CALL SP\_NOMBRE()'. Mide el tiempo de respuesta y captura la salida del procedimiento para el log de auditoría.  
Ejemplo de resultado:  
    \[CHI\] Iniciando ejecución de DEV\_CNS\_CHI.FACTURACION.SP\_REPORTE\_MENSUAL()...  
    \[CHI\] SP\_REPORTE\_MENSUAL ejecutado con éxito en 2.50 segundos. Resultado: 'Reporte generado: 15420 filas actualizadas.'  
"""

import sys  
import time  
import logging

\# Banderas de control de versión  
ES\_PYTHON\_MAYOR\_313 \= sys.version\_info \>= (3, 13)

if ES\_PYTHON\_MAYOR\_313:  
    import concurrent.futures

\# Configuración del Logger para este Skill  
logging.basicConfig(  
    level=logging.INFO,  
    format\='%(asctime)s \- ANTIGRAVITY-SKILL4 \- %(levelname)s \- %(message)s',  
    datefmt='%Y-%m-%d %H:%M:%S'  
)  
logger \= logging.getLogger(\_\_name\_\_)

def ejecutar\_stored\_procedure(cod\_pais, nombre\_sp):  
    """  
    Simula la conexión a Snowflake y la ejecución de un Stored Procedure   
    en el esquema de consumo del país correspondiente.  
    """  
    esquema\_cns \= f"DEV\_CNS\_{cod\_pais}.FACTURACION"  
    query\_call \= f"CALL {esquema\_cns}.{nombre\_sp}()"  
      
    logger.info(f"\[{cod\_pais}\] Ejecutando: {query\_call}")  
      
    tiempo\_inicio \= time.time()  
      
    \# \--- SIMULACIÓN DE CONEXIÓN Y EJECUCIÓN EN SNOWFLAKE \---  
    \# conn \= snowflake.connector.connect(...)  
    \# cursor \= conn.cursor()  
    \# cursor.execute(query\_call)  
    \# resultado\_sp \= cursor.fetchone()\[0\]   
      
    \# Simulamos un tiempo de procesamiento del SP en base de datos  
    time.sleep(2)   
      
    \# Simulamos la respuesta que típicamente devuelve un SP en Snowflake  
    resultado\_sp \= f"Proceso exitoso. Tablas de reporte en {esquema\_cns} actualizadas."  
    \# \-------------------------------------------------------  
      
    tiempo\_fin \= time.time()  
    duracion \= tiempo\_fin \- tiempo\_inicio  
      
    \# Alerta de rendimiento si tarda demasiado (simulado a \> 5 segundos para el ejemplo)  
    if duracion \> 5.0:  
        logger.warning(f"\[{cod\_pais}\] ALERTA DE RENDIMIENTO: {nombre\_sp} tardó {duracion:.2f} segundos.")  
    else:  
        logger.info(f"\[{cod\_pais}\] ÉXITO: {nombre\_sp} finalizó en {duracion:.2f} segundos.")  
          
    logger.info(f"\[{cod\_pais}\] RESPUESTA SP: {resultado\_sp}\\n")  
    return True

def procesar\_sps\_por\_pais(datos\_pais):  
    """  
    Función orquestadora que ejecuta todos los SPs configurados para un país.  
    """  
    cod\_pais \= datos\_pais\['codigo'\]  
    lista\_sps \= datos\_pais\['stored\_procedures'\]  
      
    logger.info(f"--- Iniciando recolección de reportes para {cod\_pais} \---")  
      
    for sp in lista\_sps:  
        try:  
            ejecutar\_stored\_procedure(cod\_pais, sp)  
        except Exception as e:  
            logger.error(f"\[{cod\_pais}\] FALLO crítico ejecutando {sp}: {str(e)}")

def main():  
    \# Configuración de los procedimientos a ejecutar por cada país  
    configuracion\_reportes \= \[  
        {"codigo": "CHI", "stored\_procedures": \["SP\_REPORTE\_MENSUAL", "SP\_VALIDACION\_CUADRATURA"\]},  
        {"codigo": "COL", "stored\_procedures": \["SP\_REPORTE\_MENSUAL", "SP\_VALIDACION\_CUADRATURA"\]},  
        {"codigo": "ECU", "stored\_procedures": \["SP\_REPORTE\_MENSUAL", "SP\_VALIDACION\_CUADRATURA"\]},  
        {"codigo": "PER", "stored\_procedures": \["SP\_REPORTE\_MENSUAL", "SP\_VALIDACION\_CUADRATURA"\]}  
    \]

    logger.info(f"Iniciando SKILL\_4.MD \- Stored Procedures. Python \>= 3.13: {ES\_PYTHON\_MAYOR\_313}")

    if ES\_PYTHON\_MAYOR\_313:  
        logger.info("Ejecutando en modo CONCURRENTE (Multi-hilo) por País...\\n")  
        with concurrent.futures.ThreadPoolExecutor(max\_workers=4) as executor:  
            \# Lanza la ejecución de los SPs para todos los países en paralelo  
            executor.map(procesar\_sps\_por\_pais, configuracion\_reportes)  
    else:  
        logger.info("Ejecutando en modo SECUENCIAL (Python \<= 3.13)...\\n")  
        for datos\_pais in configuracion\_reportes:  
            procesar\_sps\_por\_pais(datos\_pais)  
              
    logger.info("=== GENERACIÓN DE REPORTES (SPs) COMPLETADA \===")

if \_\_name\_\_ \== "\_\_main\_\_":  
    main()  
