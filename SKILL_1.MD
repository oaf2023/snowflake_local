# **Automatización de Pipeline ELT (SQL Server a Snowflake)**

## **1\. Metadatos del Skill**

* **Nombre del Skill:** ELT\_SQL\_to\_SNOWFLAKE\_MULTICOUNTRY  
* **Objetivo:** Automatizar la extracción de datos desde servidores SQL, su transformación (normalización y enriquecimiento) y su carga estructurada en Snowflake.  
* **Sistemas Origen:** SQL Server (Múltiples países, ej: Chile, Colombia, Ecuador, Perú).  
* **Sistema Destino:** Snowflake.

## **2\. Regla de Nomenclatura de País**

Para la creación y direccionamiento de esquemas, se utilizarán siempre las tres primeras letras del nombre del país en mayúsculas ({COD\_PAIS}).

* Ejemplos: CHILE \-\> CHI, COLOMBIA \-\> COL, ECUADOR \-\> ECU, PERU \-\> PER.

## **3\. Definición de las Cuatro Etapas del Proceso**

### **Etapa 1: Extracción (Download)**

* **Acción:** Conexión a la base de datos SQL Server correspondiente al país.  
* **Proceso:** Consultar y descargar a memoria (o almacenamiento temporal) las tablas indicadas en la configuración del proceso.

### **Etapa 2: Carga de Aterrizaje (Landing)**

* **Acción:** Inserción de los datos crudos (Raw) descargados en el esquema de Landing en Snowflake.  
* **Destino:** DEV\_LND.\_ERP\_{COD\_PAIS} (Ejemplo: DEV\_LND.\_ERP\_CHI).

### **Etapa 3: Transformación (Normalización y Enriquecimiento)**

* **Acción 1 (Normalización):** Estandarización de los headers (nombres de columnas) de las tablas. Por ejemplo, pasar todo a mayúsculas, eliminar espacios o caracteres especiales.  
* **Acción 2 (Enriquecimiento):** Cruce o cálculo para agregar el campo EAN a las tablas que lo requieran.  
* **Destino:** Carga de la data procesada en el esquema de Staging: DEV\_STG.GNM\_{COD\_PAIS}.

### **Etapa 4: Carga para Consumo (Consumption)**

* **Acción:** Movimiento final de los datos limpios, enriquecidos y estructurados listos para el negocio.  
* **Destino:** Esquema de facturación: DEV\_CNS\_{COD\_PAIS}.FACTURACION.

---

## **4\. Script de Automatización (Implementación del Skill)**

A continuación, el script en Python que ejecuta las etapas definidas. Incluye la lógica de concurrencia requerida.

Python

"""  
Nombre: automatizacion\_pipeline\_antigravity.py  
Fecha: 2026-02-26  
Utilidad: Script integral para automatizar la extracción desde SQL Server, normalización, enriquecimiento de campo EAN y carga progresiva en Snowflake (esquemas LND, STG, CNS).  
Conexiones/API:   
    \- SQL Server: pyodbc / SQLAlchemy  
    \- Snowflake: snowflake.connector  
Descripción de uso:   
    El script recibe una lista de países y tablas, extrayendo la información de SQL Server e inyectándola secuencialmente en los esquemas de Snowflake correspondientes a LND, STG y CNS.  
Ejemplo de resultado:  
    INICIO: Procesando CHILE (CHI)  
    \[ETAPA 1\] Tablas descargadas de SQL Server exitosamente.  
    \[ETAPA 2\] Datos crudos cargados en DEV\_LND.\_ERP\_CHI.  
    \[ETAPA 3\] Headers normalizados y campo EAN agregado. Cargado en DEV\_STG.GNM\_CHI.  
    \[ETAPA 4\] Datos finales publicados en DEV\_CNS\_CHI.FACTURACION.  
    FIN: CHILE completado.  
"""

import sys  
import time  
import pandas as pd  
\# Importaciones simuladas para las conexiones de base de datos  
\# import pyodbc  
\# import snowflake.connector  
\# from sqlalchemy import create\_engine

\# Banderas de control de versión  
ES\_PYTHON\_MAYOR\_313 \= sys.version\_info \>= (3, 13)

if ES\_PYTHON\_MAYOR\_313:  
    import concurrent.futures

def extraer\_sql\_server(pais, tablas):  
    """Etapa 1: Descargar de SQL Server."""  
    print(f"\[{pais}\] \[ETAPA 1\] Extrayendo tablas: {tablas} desde SQL Server...")  
    \# Lógica real de conexión pyodbc iría aquí  
    \# engine \= create\_engine(f'mssql+pyodbc://user:pass@server\_{pais}/db?driver=ODBC+Driver+17+for+SQL+Server')  
    \# df \= pd.read\_sql("SELECT \* FROM tabla", engine)  
      
    \# Simulación de DataFrame extraído  
    df\_simulado \= pd.DataFrame({  
        'Id Factura ': \[1, 2\],  
        'Cod Producto': \['A1', 'B2'\],  
        'Monto Total': \[100.50, 250.00\]  
    })  
    time.sleep(1) \# Simula tiempo de red  
    return df\_simulado

def cargar\_snowflake\_landing(df, cod\_pais):  
    """Etapa 2: Cargar crudo en DEV\_LND.\_ERP\_{COD\_PAIS}"""  
    esquema \= f"DEV\_LND.\_ERP\_{cod\_pais}"  
    print(f"\[{cod\_pais}\] \[ETAPA 2\] Cargando datos crudos en esquema: {esquema}...")  
    \# Lógica real de Snowflake iría aquí (ej. write\_pandas)  
    time.sleep(1)

def transformar\_y\_cargar\_staging(df, cod\_pais):  
    """Etapa 3: Normalizar headers, enriquecer EAN y cargar en DEV\_STG.GNM\_{COD\_PAIS}"""  
    print(f"\[{cod\_pais}\] \[ETAPA 3\] Normalizando y enriqueciendo con campo EAN...")  
      
    \# Normalizar Headers  
    df.columns \= df.columns.str.strip().str.upper().str.replace(' ', '\_')  
      
    \# Enriquecer con campo EAN (Simulación de lógica de cruce)  
    \# df \= df.merge(df\_ean, on='COD\_PRODUCTO', how='left')  
    df\['EAN'\] \= df\['COD\_PRODUCTO'\].apply(lambda x: f"779000000{x}")  
      
    esquema \= f"DEV\_STG.GNM\_{cod\_pais}"  
    print(f"\[{cod\_pais}\] \[ETAPA 3\] Cargando en esquema: {esquema}...")  
    time.sleep(1)  
    return df

def publicar\_snowflake\_consumption(df, cod\_pais):  
    """Etapa 4: Cargar esquema DEV\_CNS\_{COD\_PAIS}.FACTURACION"""  
    esquema\_tabla \= f"DEV\_CNS\_{cod\_pais}.FACTURACION"  
    print(f"\[{cod\_pais}\] \[ETAPA 4\] Publicando tabla final en: {esquema\_tabla}...")  
    time.sleep(1)  
    print(f"\[{cod\_pais}\] \---\> PROCESO COMPLETADO EXITOSAMENTE.\\n")

def ejecutar\_pipeline\_pais(datos\_pais):  
    """Orquesta las 4 etapas para un país específico."""  
    nombre\_pais, cod\_pais, tablas \= datos\_pais  
    print(f"--- INICIANDO PIPELINE PARA {nombre\_pais} ({cod\_pais}) \---")  
      
    try:  
        \# Etapa 1  
        df\_bruto \= extraer\_sql\_server(nombre\_pais, tablas)  
          
        \# Etapa 2  
        cargar\_snowflake\_landing(df\_bruto, cod\_pais)  
          
        \# Etapa 3  
        df\_transformado \= transformar\_y\_cargar\_staging(df\_bruto, cod\_pais)  
          
        \# Etapa 4  
        publicar\_snowflake\_consumption(df\_transformado, cod\_pais)  
          
    except Exception as e:  
        print(f"\[{cod\_pais}\] ERROR en el pipeline: {e}")

def main():  
    \# Configuración de los países a procesar (Chile, Colombia, Ecuador, Peru)  
    configuracion\_procesos \= \[  
        ("CHILE", "CHI", \["Facturas\_Historicas"\]),  
        ("COLOMBIA", "COL", \["Facturas\_Historicas"\]),  
        ("ECUADOR", "ECU", \["Facturas\_Historicas"\]),  
        ("PERU", "PER", \["Facturas\_Historicas"\])  
    \]

    print(f"Iniciando SKILL\_1.MD \- Pipeline de Datos. Python \>= 3.13: {ES\_PYTHON\_MAYOR\_313}")

    if ES\_PYTHON\_MAYOR\_313:  
        print("Ejecutando en modo CONCURRENTE (Multi-hilo)...\\n")  
        with concurrent.futures.ThreadPoolExecutor(max\_workers=4) as executor:  
            \# Somete cada país como una tarea independiente en paralelo  
            executor.map(ejecutar\_pipeline\_pais, configuracion\_procesos)  
    else:  
        print("Ejecutando en modo SECUENCIAL (Python \<= 3.13 o sin soporte multihilo asíncrono avanzado)...\\n")  
        for datos\_pais in configuracion\_procesos:  
            ejecutar\_pipeline\_pais(datos\_pais)

if \_\_name\_\_ \== "\_\_main\_\_":  
    main()

---

