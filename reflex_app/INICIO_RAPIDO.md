# ⚡ INICIO RÁPIDO - Reflex Prototype

## 🚀 Ejecutar el Prototipo

### Opción 1: Instalación Completa (Primera vez)

```powershell
# 1. Navegar al directorio
cd "c:\Ciencia de Datos\SnowFlake_local\reflex_app"

# 2. Crear entorno virtual (opcional pero recomendado)
python -m venv venv
.\venv\Scripts\Activate.ps1

# 3. Instalar dependencias
pip install -r requirements.txt

# 4. Verificar que el archivo .env existe en la raíz del proyecto
# (debe estar en c:\Ciencia de Datos\SnowFlake_local\.env)

# 5. Inicializar Reflex (solo primera vez)
reflex init

# 6. Ejecutar aplicación
reflex run
```

### Opción 2: Ejecución Rápida (Ya instalado)

```powershell
cd "c:\Ciencia de Datos\SnowFlake_local\reflex_app"
reflex run
```

## 🌐 Acceso

Una vez ejecutado, abrir en navegador:
- **Frontend:** http://localhost:3000
- **Backend API:** http://localhost:8000

## 🧪 Probar Funcionalidades

### 1. Prueba de Conexiones:
- Seleccionar país en sidebar (CHILE, COLOMBIA, ECUADOR)
- Click en "Probar Snowflake" (debe mostrar ✅ Conectado)
- Click en "Probar SQL Server" (debe mostrar ✅ Conectado si VPN activa)

### 2. Simular Descarga:
- Seleccionar país y tabla
- Click en "Iniciar Descarga"
- Observar progress bar (0% → 100%)
- Ver tabla con datos simulados
- Probar paginación (botones « ‹ › »)

## ⚠️ Troubleshooting

### Error: "reflex: command not found"
```powershell
pip install reflex --upgrade
python -m reflex run
```

### Error: "No module named 'reflex_app'"
Verificar que estás en el directorio correcto:
```powershell
cd "c:\Ciencia de Datos\SnowFlake_local\reflex_app"
pwd  # Debe mostrar: ...SnowFlake_local\reflex_app
```

### Error: "Node.js not found"
Instalar Node.js desde: https://nodejs.org/ (versión LTS)

### Error de conexión a Snowflake
Verificar archivo `.env` en raíz del proyecto con:
```env
SNOWFLAKE_ACCOUNT=...
SNOWFLAKE_USER=...
SNOWFLAKE_PASSWORD=...
```

### Error de conexión a SQL Server
1. Verificar VPN activa
2. Verificar credenciales en `.env`:
```env
MSSQL_CHILE_USER=...
MSSQL_CHILE_PASSWORD=...
```

## 🔄 Reiniciar Servidor

Si la app se comporta extraño:
```powershell
# Detener con Ctrl+C
# Limpiar caché
rm -r .web/

# Volver a ejecutar
reflex run
```

## 📊 Estado Actual

✅ **Funcional:**
- Conexión Snowflake
- Conexión SQL Server
- UI completa con estilos
- Sistema de mensajes
- Progress bar animada
- Tabla con paginación

⚠️ **Simulado (placeholder):**
- Descarga de tablas (datos de ejemplo)

❌ **Pendiente:**
- Descarga real desde SQL Server
- Carga a Snowflake (LND/STG)
- Reportes CNS
- Sistema de Novedades

## 📝 Arquitectura

```
reflex_app/
├── reflex_app.py      → UI (página web)
├── state.py           → Lógica de estado
├── styles.py          → Estilos CSS
├── config.py          → Configuración
├── agents/
│   └── connection_agent.py → Conexiones DB
└── utils/
    ├── validators.py  → Validación de nombres
    └── helpers.py     → Funciones auxiliares
```

## 🎯 Comparación con Streamlit

| Característica | Streamlit | Reflex |
|----------------|-----------|--------|
| Comando | `streamlit run app.py` | `reflex run` |
| Puerto | 8501 | 3000 (frontend) + 8000 (backend) |
| Recarga | Automática | Automática |
| Estado | Implícito | Explícito (State class) |
| Estilos | Limitado | Total control |

## 💡 Siguiente Paso

Revisar documentación completa en [README.md](README.md) y evaluación en [EVALUACION.md](EVALUACION.md).

---

**Desarrollado:** 2026-02-19  
**Versión:** 1.0.0 (Prototipo Fase 1)
