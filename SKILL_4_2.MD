* ### **Archivo de Configuración JSON**

* Crea un archivo llamado config\_descargas.json y pega el siguiente contenido:  
* JSON  
* {  
*   "\_metadata": {  
*     "Nombre": "config\_descargas.json",  
*     "Fecha": "2026-02-26",  
*     "Utilidad": "Archivo de configuración centralizado en formato JSON para parametrizar la temporalidad de extracciones y las tablas a procesar por país en el pipeline hacia Snowflake.",  
*     "Conexiones\_API": "Consumido localmente por los scripts de Python (usando la librería estándar 'json'). No realiza conexiones por sí mismo.",  
*     "Descripcion\_de\_uso": "Define los meses de historia a extraer (carga inicial vs. diaria/mensual) y lista las tablas objetivo para los esquemas LND, STG y CNS.",  
*     "Ejemplo\_de\_resultado": "Al ser parseado por \`json.load()\` en Python, devuelve un diccionario estructurado que el script multihilo utiliza para orquestar las descargas en paralelo.",  
*     "Concurrencia": "Al ser un archivo de configuración estático, la concurrencia y validación de versión (Python \>= 3.13) se manejan en el script de Python que lee este archivo."  
*   },  
*   "configuracion\_temporal": {  
*     "carga\_inicial\_meses": 48,  
*     "carga\_incremental\_meses": 6  
*   },  
*   "configuracion\_historico": {  
*     "alertar\_cambios\_cns": true,  
*     "sufijo\_respaldo": "\_OLD"  
*   },  
*   "paises\_objetivo": {  
*     "CHILE": {  
*       "codigo": "CHI",  
*       "esquemas": {  
*         "landing": "DEV\_LND.\_ERP\_CHI",  
*         "staging": "DEV\_STG.GNM\_CHI",  
*         "consumo": "DEV\_CNS\_CHI.FACTURACION"  
*       },  
*       "tablas\_a\_procesar": \[  
*         "FACTURAS\_CABECERA",  
*         "FACTURAS\_DETALLE",  
*         "MAESTRO\_CLIENTES"  
*       \]  
*     },  
*     "COLOMBIA": {  
*       "codigo": "COL",  
*       "esquemas": {  
*         "landing": "DEV\_LND.\_ERP\_COL",  
*         "staging": "DEV\_STG.GNM\_COL",  
*         "consumo": "DEV\_CNS\_COL.FACTURACION"  
*       },  
*       "tablas\_a\_procesar": \[  
*         "FACTURAS\_CABECERA",  
*         "FACTURAS\_DETALLE",  
*         "MAESTRO\_CLIENTES"  
*       \]  
*     },  
*     "ECUADOR": {  
*       "codigo": "ECU",  
*       "esquemas": {  
*         "landing": "DEV\_LND.\_ERP\_ECU",  
*         "staging": "DEV\_STG.GNM\_ECU",  
*         "consumo": "DEV\_CNS\_ECU.FACTURACION"  
*       },  
*       "tablas\_a\_procesar": \[  
*         "FACTURAS\_CABECERA",  
*         "FACTURAS\_DETALLE",  
*         "MAESTRO\_CLIENTES"  
*       \]  
*     },  
*     "PERU": {  
*       "codigo": "PER",  
*       "esquemas": {  
*         "landing": "DEV\_LND.\_ERP\_PER",  
*         "staging": "DEV\_STG.GNM\_PER",  
*         "consumo": "DEV\_CNS\_PER.FACTURACION"  
*       },  
*       "tablas\_a\_procesar": \[  
*         "FACTURAS\_CABECERA",  
*         "FACTURAS\_DETALLE",  
*         "MAESTRO\_CLIENTES"  
*       \]  
*     }  
*   }  
* }


