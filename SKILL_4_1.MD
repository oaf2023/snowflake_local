### **Archivo de Configuración YAML**

Crea un archivo llamado config\_descargas.yaml en el mismo directorio donde ejecutes tus scripts de Python y pega el siguiente contenido:

YAML

\# Nombre: config\_descargas.yaml  
\# Fecha: 2026-02-26  
\# Utilidad: Archivo de configuración centralizado para parametrizar la temporalidad de extracciones y las tablas a procesar por país en el pipeline hacia Snowflake.  
\# Conexiones/API: Consumido localmente por los scripts de Python (ej. skill\_3\_antigravity\_temporalidad\_historico.py). No realiza conexiones por sí mismo.  
\# Descripción de uso: Define los meses de historia a extraer (carga inicial vs. diaria/mensual) y lista las tablas objetivo para los esquemas LND, STG y CNS.  
\# Ejemplo de resultado:   
\#   Al ser parseado por \`yaml.safe\_load()\` en Python, devuelve un diccionario estructurado que el script multihilo utiliza para orquestar las descargas en paralelo.  
\#   (Nota: Al ser un archivo de configuración estático, la concurrencia se maneja en el script de Python que lo lee).

configuracion\_temporal:  
  \# Define los meses de antigüedad para la primera ejecución histórica (ej: 4 años \= 48 meses)  
  carga\_inicial\_meses: 48  
  \# Define los meses de antigüedad para las descargas recurrentes (ej: 6 meses)  
  carga\_incremental\_meses: 6

configuracion\_historico:  
  \# Bandera para activar o desactivar las alertas si un registro del pasado cambia en SQL Server  
  alertar\_cambios\_cns: true  
  \# Sufijo utilizado para respaldar la foto anterior en LND y STG  
  sufijo\_respaldo: "\_OLD"

paises\_objetivo:  
  CHILE:  
    codigo: "CHI"  
    esquemas:  
      landing: "DEV\_LND.\_ERP\_CHI"  
      staging: "DEV\_STG.GNM\_CHI"  
      consumo: "DEV\_CNS\_CHI.FACTURACION"  
    tablas\_a\_procesar:  
      \- "FACTURAS\_CABECERA"  
      \- "FACTURAS\_DETALLE"  
      \- "MAESTRO\_CLIENTES"

  COLOMBIA:  
    codigo: "COL"  
    esquemas:  
      landing: "DEV\_LND.\_ERP\_COL"  
      staging: "DEV\_STG.GNM\_COL"  
      consumo: "DEV\_CNS\_COL.FACTURACION"  
    tablas\_a\_procesar:  
      \- "FACTURAS\_CABECERA"  
      \- "FACTURAS\_DETALLE"  
      \- "MAESTRO\_CLIENTES"

  ECUADOR:  
    codigo: "ECU"  
    esquemas:  
      landing: "DEV\_LND.\_ERP\_ECU"  
      staging: "DEV\_STG.GNM\_ECU"  
      consumo: "DEV\_CNS\_ECU.FACTURACION"  
    tablas\_a\_procesar:  
      \- "FACTURAS\_CABECERA"  
      \- "FACTURAS\_DETALLE"  
      \- "MAESTRO\_CLIENTES"

  PERU:  
    codigo: "PER"  
    esquemas:  
      landing: "DEV\_LND.\_ERP\_PER"  
      staging: "DEV\_STG.GNM\_PER"  
      consumo: "DEV\_CNS\_PER.FACTURACION"  
    tablas\_a\_procesar:  
      \- "FACTURAS\_CABECERA"  
      \- "FACTURAS\_DETALLE"  
      \- "MAESTRO\_CLIENTES"

---

### **Puntos clave de este diseño YAML:**

* **Escalabilidad:** Si mañana necesitas agregar un nuevo país (ej. México \- MEX), solo agregas un bloque más bajo paises\_objetivo sin tocar el código Python.  
* **Flexibilidad de Tablas:** Puedes definir que en Chile se descarguen 5 tablas y en Perú solo 2, ajustando la lista bajo tablas\_a\_procesar.  
* **Control Central:** Si decides que la carga incremental debe ser de 3 meses en lugar de 6, cambias el valor en carga\_incremental\_meses: 3 y todo el pipeline de Python se ajustará automáticamente en la siguiente ejecución.

