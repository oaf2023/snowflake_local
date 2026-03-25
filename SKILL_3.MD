

# **Configuración Temporal, Rotación de Tablas y Control de Cambios Históricos**

## **1\. Metadatos del Skill**

* **Nombre del Skill:** TEMPORAL\_CONFIG\_AND\_HISTORICAL\_MERGE  
* **Objetivo:** Administrar la ventana de tiempo de las descargas de datos mediante un archivo de configuración .yaml, gestionar la rotación de tablas en Landing y Staging (renombrando a \_OLD), y mantener un control estricto de cambios (auditoría/alertas) en el esquema histórico de Consumo.  
* **Componentes Core:**  
  * **Archivo YAML:** config\_descargas.yaml que centraliza los parámetros de tiempo (ej. 4 años carga inicial, 6 meses carga incremental).  
  * **Rotador de Tablas (LND/STG):** Lógica que ejecuta RENAME TO tabla\_OLD antes de insertar la nueva foto de los últimos 6 meses.  
  * **Motor de Merge (CNS):** Lógica que compara el registro entrante con el histórico. Si el ID coincide pero los valores difieren, registra el cambio y emite una alerta.

## **2\. Reglas de Negocio Definidas**

1. **Temporalidad:** Definida dinámicamente. La primera vez se puede setear a 48 meses (4 años), luego se ajusta a 6 meses para la operación diaria/mensual.  
2. **Esquemas LND y STG:** Son "fotos" del periodo configurado (ej. 6 meses). La tabla anterior se respalda agregando el sufijo \_OLD. Si ya existe un \_OLD, se sobreescribe o elimina previamente.  
3. **Esquema CNS:** Es el repositorio histórico definitivo. No se borra nada. Se realiza un cruce por llave primaria (ej. Id\_Factura). Si hay diferencias en campos no clave (ej. Monto, Estado), se alerta al sistema y se actualiza (o versiona) el registro.

---

## **3\. Script de Automatización (Implementación)**

El siguiente script en Python genera automáticamente el archivo .yaml de prueba si no existe, lo lee y ejecuta la simulación de rotación y *merge* en Snowflake.

Python

"""  
Nombre: skill\_3\_antigravity\_temporalidad\_historico.py  
Fecha: 2026-02-26  
Utilidad: Gestiona la temporalidad de extracciones vía YAML, rota tablas en LND/STG (sufijo \_OLD) y realiza un control de cambios (Merge/Upsert) con alertas en el esquema CNS.  
Conexiones/API:   
    \- yaml (PyYAML): Para lectura/escritura de configuración.  
    \- snowflake.connector (Simulado): Para ejecución de DDL (RENAME) y DML (MERGE).  
Descripción de uso:   
    El script crea un archivo 'config\_descargas.yaml', lo parsea para obtener los meses de descarga. Luego, por cada país, renombra las tablas en LND y STG, e inyecta los datos en CNS verificando si hay cambios en registros preexistentes para lanzar alertas.  
Ejemplo de resultado:  
    \[CHI\] \- LND: Renombrando Facturas a Facturas\_OLD. Creando nueva tabla con datos de últimos 6 meses.  
    \[CHI\] \- STG: Renombrando Facturas a Facturas\_OLD. Creando nueva tabla.  
    \[CHI\] \- CNS: Comparando registros... ¡ALERTA\! El registro ID 1045 ha cambiado su campo 'ESTADO'. Actualizando histórico.  
"""

import sys  
import time  
import os  
import logging  
\# Requiere instalación de PyYAML: pip install pyyaml  
try:  
    import yaml  
except ImportError:  
    print("ERROR: La librería 'yaml' no está instalada. Ejecute: pip install pyyaml")  
    sys.exit(1)

\# Banderas de control de versión para concurrencia  
\# Se usa \> 3.13 según el requerimiento de versiones superiores a 3.13  
ES\_PYTHON\_SUPERIOR\_313 \= sys.version\_info \> (3, 13)

if ES\_PYTHON\_SUPERIOR\_313:  
    import concurrent.futures

\# Configuración del Logger  
logging.basicConfig(  
    level=logging.INFO,  
    format\='%(asctime)s \- ANTIGRAVITY-SKILL3 \- %(levelname)s \- %(message)s',  
    datefmt='%Y-%m-%d %H:%M:%S'  
)  
logger \= logging.getLogger(\_\_name\_\_)

\# \=============================================================================  
\# GESTIÓN DEL ARCHIVO YAML  
\# \=============================================================================  
ARCHIVO\_YAML \= 'config\_descargas.yaml'

def generar\_yaml\_inicial():  
    """Genera el archivo YAML de configuración si no existe en el directorio."""  
    if not os.path.exists(ARCHIVO\_YAML):  
        config\_data \= {  
            'configuracion\_global': {  
                'carga\_inicial\_meses': 48,  \# 4 años  
                'carga\_incremental\_meses': 6 \# 6 meses  
            },  
            'paises': {  
                'CHILE': {'codigo': 'CHI', 'tablas': \['FACTURAS', 'CLIENTES'\]},  
                'COLOMBIA': {'codigo': 'COL', 'tablas': \['FACTURAS', 'CLIENTES'\]},  
                'ECUADOR': {'codigo': 'ECU', 'tablas': \['FACTURAS', 'CLIENTES'\]},  
                'PERU': {'codigo': 'PER', 'tablas': \['FACTURAS', 'CLIENTES'\]}  
            }  
        }  
        with open(ARCHIVO\_YAML, 'w') as file:  
            yaml.dump(config\_data, file, default\_flow\_style=False, sort\_keys=False)  
        logger.info(f"Archivo de configuración '{ARCHIVO\_YAML}' generado con éxito.")

def leer\_configuracion():  
    """Lee y retorna los parámetros del archivo YAML."""  
    with open(ARCHIVO\_YAML, 'r') as file:  
        return yaml.safe\_load(file)

\# \=============================================================================  
\# LÓGICA DE ROTACIÓN Y CONTROL DE CAMBIOS  
\# \=============================================================================  
def rotar\_tablas\_lnd\_stg(cod\_pais, tabla, meses\_descarga):  
    """  
    Simula la rotación de tablas en Landing y Staging.  
    Tabla actual pasa a ser Tabla\_OLD, y se crea la nueva con la data reciente.  
    """  
    esquemas \= \[f"DEV\_LND.\_ERP\_{cod\_pais}", f"DEV\_STG.GNM\_{cod\_pais}"\]  
      
    for esquema in esquemas:  
        logger.info(f"\[{cod\_pais}\] \[{esquema}\] Eliminando {tabla}\_OLD si existe...")  
        \# Simulación: cursor.execute(f"DROP TABLE IF EXISTS {esquema}.{tabla}\_OLD")  
          
        logger.info(f"\[{cod\_pais}\] \[{esquema}\] Renombrando {tabla} a {tabla}\_OLD...")  
        \# Simulación: cursor.execute(f"ALTER TABLE IF EXISTS {esquema}.{tabla} RENAME TO {esquema}.{tabla}\_OLD")  
          
        logger.info(f"\[{cod\_pais}\] \[{esquema}\] Insertando nueva descarga ({meses\_descarga} meses) en {tabla}...")  
        \# Simulación de Inserción  
        time.sleep(0.5)

def procesar\_merge\_cns\_historico(cod\_pais, tabla):  
    """  
    Simula el proceso de Merge en Consumo para mantener histórico y alertar cambios.  
    """  
    esquema\_cns \= f"DEV\_CNS\_{cod\_pais}.FACTURACION"  
    logger.info(f"\[{cod\_pais}\] \[{esquema\_cns}\] Iniciando proceso de Merge/Control de cambios en tabla {tabla}...")  
      
    \# SIMULACIÓN DE DETECCIÓN DE CAMBIOS  
    \# En la realidad esto es un MERGE en SQL donde capturamos los registros que hacen 'MATCH'   
    \# pero tienen diferencias en columnas atributos.  
    cambios\_detectados \= \[  
        {"id\_registro": "FAC-9921", "campo\_modificado": "MONTO", "valor\_anterior": 100, "valor\_nuevo": 150},  
        {"id\_registro": "FAC-9928", "campo\_modificado": "ESTADO", "valor\_anterior": "PENDIENTE", "valor\_nuevo": "PAGADO"}  
    \]  
      
    time.sleep(1) \# Simulando tiempo de cómputo en DB  
      
    if cambios\_detectados:  
        for cambio in cambios\_detectados:  
            logger.warning(f"\[{cod\_pais}\] ¡ALERTA DE CAMBIO EN HISTÓRICO\! Tabla: {tabla} | ID: {cambio\['id\_registro'\]} | "  
                           f"Campo: {cambio\['campo\_modificado'\]} cambió de '{cambio\['valor\_anterior'\]}' a '{cambio\['valor\_nuevo'\]}'.")  
            \# Aquí se insertaría en una tabla de log de auditoría en Snowflake  
    else:  
        logger.info(f"\[{cod\_pais}\] No se detectaron modificaciones en registros históricos existentes.")  
          
    logger.info(f"\[{cod\_pais}\] \[{esquema\_cns}\] Registros nuevos insertados. Histórico actualizado.\\n")

def ejecutar\_pipeline\_temporal(datos\_pais, config\_global):  
    """Orquesta la rotación LND/STG y el Merge CNS para un país específico."""  
    nombre\_pais \= datos\_pais\['nombre'\]  
    cod\_pais \= datos\_pais\['codigo'\]  
    tablas \= datos\_pais\['tablas'\]  
      
    \# Por defecto usamos incremental, pero se podría parametrizar si es primera carga  
    meses\_descarga \= config\_global\['carga\_incremental\_meses'\]   
      
    for tabla in tablas:  
        logger.info(f"--- Procesando Tabla: {tabla} para {nombre\_pais} ({cod\_pais}) \---")  
        try:  
            rotar\_tablas\_lnd\_stg(cod\_pais, tabla, meses\_descarga)  
            procesar\_merge\_cns\_historico(cod\_pais, tabla)  
        except Exception as e:  
            logger.error(f"\[{cod\_pais}\] Error procesando la tabla {tabla}: {e}")

\# \=============================================================================  
\# EJECUCIÓN PRINCIPAL CON CONTROL DE CONCURRENCIA  
\# \=============================================================================  
def main():  
    logger.info(f"Iniciando SKILL\_3.MD \- Temporalidad e Histórico. Python \> 3.13: {ES\_PYTHON\_SUPERIOR\_313}")  
      
    generar\_yaml\_inicial()  
    configuracion \= leer\_configuracion()  
      
    config\_global \= configuracion\['configuracion\_global'\]  
    paises\_dict \= configuracion\['paises'\]  
      
    \# Transformar diccionario en lista de diccionarios para iteración  
    lista\_paises \= \[{'nombre': k, 'codigo': v\['codigo'\], 'tablas': v\['tablas'\]} for k, v in paises\_dict.items()\]

    if ES\_PYTHON\_SUPERIOR\_313:  
        logger.info("Ejecutando en modo CONCURRENTE (Multi-hilo) por País...\\n")  
        with concurrent.futures.ThreadPoolExecutor(max\_workers=4) as executor:  
            \# Pasamos config\_global a cada ejecución usando list comprehensions o partials  
            futuros \= \[executor.submit(ejecutar\_pipeline\_temporal, pais, config\_global) for pais in lista\_paises\]  
            concurrent.futures.wait(futuros)  
    else:  
        logger.info("Ejecutando en modo SECUENCIAL (Python \<= 3.13)...\\n")  
        for pais in lista\_paises:  
            ejecutar\_pipeline\_temporal(pais, config\_global)  
              
    logger.info("=== PROCESO DE ACTUALIZACIÓN HISTÓRICA COMPLETADO \===")

if \_\_name\_\_ \== "\_\_main\_\_":  
    main()  
