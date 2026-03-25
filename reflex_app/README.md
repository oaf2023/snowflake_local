# ❄️ Snowflake Data Factory - Versión Reflex (Prototipo)

## 📋 Descripción

Prototipo funcional de migración de Streamlit a Reflex para la aplicación Snowflake Data Factory ETL. Esta versión implementa las funcionalidades core para evaluar la viabilidad de migración completa.

**Estado:** 🚧 PROTOTIPO - FASE 1 (Semana 1-2)

## 🎯 Funcionalidades Implementadas

### ✅ Completadas en Fase 1:
- [x] Configuración inicial de proyecto Reflex
- [x] Módulo de validadores y utilidades
- [x] Módulo de conexiones a SQL Server y Snowflake
- [x] State class con manejo de estado reactivo
- [x] UI básica con sidebar y panel principal
- [x] Prueba de conexiones (Snowflake + SQL Server)
- [x] Sistema de mensajes (success/error/warning/info)
- [x] Progress bar con actualización asíncrona
- [x] Visualización de datos con paginación
- [x] Estilos CSS personalizados (tonos celestes + fondo gris)

### 🚧 En Desarrollo:
- [ ] ETLAgent completo (descarga real desde SQL Server)
- [ ] Carga a capa LND (Snowflake)
- [ ] Transformación a capa STG
- [ ] Sistema de Reportes CNS
- [ ] Agente de Novedades
- [ ] Agente de Calidad de Datos (DQ)

## 🛠️ Instalación

### Pre-requisitos:
- **Python 3.11** instalado en el sistema (verificar con `py -0`)
- Node.js 16+ (requerido por Reflex para frontend)
- Acceso a bases de datos SQL Server (vía VPN)
- Credenciales de Snowflake

### Paso 1: Crear entorno virtual con Python 3.11

```bash
cd reflex_app
py -3.11 -m venv venv
```

### Paso 2: Activar entorno virtual

**Windows PowerShell:**
```powershell
.\venv\Scripts\Activate.ps1
```

**Windows CMD:**
```cmd
venv\Scripts\activate.bat
```

Verificar versión:
```bash
python --version  # Debe mostrar Python 3.11.x
```

### Paso 3: Instalar dependencias

```bash
pip install -r requirements.txt
```

### Paso 4: Configurar variables de entorno

Crear archivo `.env` en la raíz del proyecto (copiar desde proyecto principal):

```env
# Snowflake
SNOWFLAKE_ACCOUNT=tu_cuenta
SNOWFLAKE_USER=tu_usuario
SNOWFLAKE_PASSWORD=tu_password
SNOWFLAKE_WAREHOUSE=COMPUTE_WH
SNOWFLAKE_ROLE=SYSADMIN

# SQL Server - Chile
MSSQL_CHILE_USER=usuario
MSSQL_CHILE_PASSWORD=password

# SQL Server - Colombia
MSSQL_COLOMBIA_USER=usuario
MSSQL_COLOMBIA_PASSWORD=password

# SQL Server - Ecuador
MSSQL_ECUADOR_USER=usuario
MSSQL_ECUADOR_PASSWORD=password
```

### Paso 5: Inicializar Reflex

```bash
reflex init
```

### Paso 6: Ejecutar aplicación

```bash
reflex run
```

La aplicación estará disponible en:
- **Frontend:** http://localhost:3000
- **Backend:** http://localhost:8000

## 📂 Estructura del Proyecto

```
reflex_app/
├── reflex_app.py           # Aplicación principal (UI)
├── state.py                # State class (lógica de estado)
├── config.py               # Configuración centralizada
├── styles.py               # Estilos CSS personalizados
├── rxconfig.py             # Configuración de Reflex
├── requirements.txt        # Dependencias de Python
├── agents/
│   ├── __init__.py
│   ├── connection_agent.py # Agente de conexiones DB
│   └── etl_agent.py        # [A implementar] Agente ETL
├── utils/
│   ├── __init__.py
│   ├── validators.py       # Validación de nombres
│   └── helpers.py          # Funciones auxiliares
└── README.md               # Este archivo
```

## 🚀 Uso

### Probar Conexiones:

1. Seleccionar país en sidebar
2. Click en "Probar Snowflake"
3. Click en "Probar SQL Server"
4. Verificar mensajes de éxito/error

### Descargar Tabla (Simulación):

1. Seleccionar país
2. Seleccionar tabla
3. Click en "Iniciar Descarga"
4. Observar progress bar y preview de datos

## 📊 Comparativa Streamlit vs Reflex

### Streamlit (`streamlit_app_vpn2.py`):
- **Líneas de código:** ~1324
- **Modelo:** Re-ejecuta todo el script en cada interacción
- **Estado:** Implícito con `st.session_state`
- **UI:** Componentes limitados pero fáciles de usar
- **Tiempo de desarrollo:** Rápido (horas)

### Reflex (este prototipo):
- **Líneas de código:** ~800 (más modular)
- **Modelo:** Eventos + State reactivo
- **Estado:** Explícito con State classes
- **UI:** Componentes React altamente customizables
- **Tiempo de desarrollo:** Medio-Lento (días)

## 🎨 Diseño

**Paleta de colores:**
- **Fondo:** `#0f1419` (gris oscuro)
- **Acentos:** `#00d4ff` (cyan brillante)
- **Secundario:** `#00a8cc` (cyan oscuro)

**Tipografía:**
- **Principal:** Space Grotesk (moderna, geométrica)
- **Fallback:** Inter, system-ui

**Estética:** Minimalismo brutal con tonos celestes según `SKILL.MD`

## ⚠️ Limitaciones Actuales del Prototipo

1. **Descarga de tablas:** Actualmente es una simulación con datos de ejemplo
2. **Carga a Snowflake:** No implementada aún
3. **Reportes CNS:** No disponible
4. **Sistema de Novedades:** No disponible
5. **Calidad de Datos (DQ):** No disponible
6. **Exportación CSV:** No disponible

## 📝 Próximos Pasos (Fase 2)

### Semana 3 - Evaluación:
1. Documentar experiencia de desarrollo (este README)
2. Realizar benchmarks de performance
3. Identificar gaps funcionales
4. Decidir ruta: Migración completa / Híbrido / Optimizar Streamlit

## 🔧 Troubleshooting

### Error: "reflex: command not found"
Asegurarse que el entorno virtual está activado:
```bash
# Verificar activación (debe aparecer (venv) en el prompt)
# Windows PowerShell:
.\\venv\\Scripts\\Activate.ps1

# Reinstalar reflex si es necesario
pip install reflex --upgrade
```

### Error: "Node.js not found"
Instalar Node.js desde https://nodejs.org/ (versión LTS recomendada)

### Error de conexión a SQL Server
Verificar:
- VPN activa
- Credenciales correctas en `.env`
- Entorno virtual activado (drivers ya instalados)

### Error de conexión a Snowflake
Verificar:
- Credenciales correctas en `.env`
- Conectividad a internet
- Entorno virtual activado (driver ya instalado)

### Desactivar entorno virtual
```bash
deactivate
```

### Eliminar y recrear entorno (si hay problemas)
```bash
# Desactivar primero
deactivate
# Eliminar carpeta venv
Remove-Item -Recurse -Force venv
# Recrear
py -3.11 -m venv venv
.\\venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
```

## 📚 Referencias

- **Reflex Documentation:** https://reflex.dev/docs
- **Archivo original:** `streamlit_app_vpn2.py`
- **Guía de estilo:** `SKILL.MD`
- **Estándares de código:** `AGENTS.MD`

## 👨‍💻 Desarrollo

**Autor:** AI Agent / Oscar Fontana  
**Fecha:** 2026-02-19  
**Versión:** 1.0.0 (Prototipo)  
**Lenguaje:** Python 3.11.4 / React (generado por Reflex)  
**Entorno:** Virtual Environment (venv)  

## 📄 Licencia

Uso interno - Snowflake Data Factory

---

**NOTA:** Este es un prototipo de evaluación. Para uso en producción, se requiere completar la implementación de ETLAgent, reportes CNS y sistema de novedades.
