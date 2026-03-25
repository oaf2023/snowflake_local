# ============================================================================
# Script de instalación automatizada para Reflex Prototype
# ============================================================================
# Uso: .\install.ps1

Write-Host "=" -ForegroundColor Cyan -NoNewline
Write-Host "="*75 -ForegroundColor Cyan
Write-Host " ❄️  SNOWFLAKE DATA FACTORY - REFLEX PROTOTYPE" -ForegroundColor Cyan
Write-Host " Instalación Automatizada" -ForegroundColor Cyan
Write-Host "="*76 -ForegroundColor Cyan

# Variables
$PROJECT_DIR = $PSScriptRoot
$VENV_DIR = Join-Path $PROJECT_DIR "venv"
$ENV_FILE = Join-Path (Split-Path $PROJECT_DIR) ".env"

# Verificar Python
Write-Host "`n[1/6] Verificando Python..." -ForegroundColor Yellow
try {
    $pythonVersion = python --version 2>&1
    Write-Host "✅ Python encontrado: $pythonVersion" -ForegroundColor Green
} catch {
    Write-Host "❌ Python no encontrado. Instalar Python 3.10+ desde https://www.python.org/" -ForegroundColor Red
    exit 1
}

# Verificar Node.js
Write-Host "`n[2/6] Verificando Node.js..." -ForegroundColor Yellow
try {
    $nodeVersion = node --version 2>&1
    Write-Host "✅ Node.js encontrado: $nodeVersion" -ForegroundColor Green
} catch {
    Write-Host "⚠️  Node.js no encontrado. Reflex lo requiere." -ForegroundColor Yellow
    Write-Host "   Instalar desde: https://nodejs.org/ (versión LTS)" -ForegroundColor Yellow
    $continue = Read-Host "¿Continuar de todos modos? (y/n)"
    if ($continue -ne "y") {
        exit 1
    }
}

# Crear entorno virtual
Write-Host "`n[3/6] Creando entorno virtual..." -ForegroundColor Yellow
if (Test-Path $VENV_DIR) {
    Write-Host "⚠️  Entorno virtual ya existe, omitiendo..." -ForegroundColor Yellow
} else {
    python -m venv venv
    Write-Host "✅ Entorno virtual creado" -ForegroundColor Green
}

# Activar entorno virtual
Write-Host "`n[4/6] Activando entorno virtual..." -ForegroundColor Yellow
$activateScript = Join-Path $VENV_DIR "Scripts\Activate.ps1"
if (Test-Path $activateScript) {
    & $activateScript
    Write-Host "✅ Entorno virtual activado" -ForegroundColor Green
} else {
    Write-Host "❌ No se pudo activar el entorno virtual" -ForegroundColor Red
}

# Instalar dependencias
Write-Host "`n[5/6] Instalando dependencias de Python..." -ForegroundColor Yellow
pip install --upgrade pip
pip install -r requirements.txt
Write-Host "✅ Dependencias instaladas" -ForegroundColor Green

# Verificar archivo .env
Write-Host "`n[6/6] Verificando archivo .env..." -ForegroundColor Yellow
if (Test-Path $ENV_FILE) {
    Write-Host "✅ Archivo .env encontrado: $ENV_FILE" -ForegroundColor Green
} else {
    Write-Host "⚠️  Archivo .env NO encontrado en: $ENV_FILE" -ForegroundColor Yellow
    Write-Host "   Crear archivo .env con las credenciales necesarias" -ForegroundColor Yellow
}

# Inicializar Reflex
Write-Host "`n[EXTRA] Inicializando Reflex..." -ForegroundColor Yellow
try {
    reflex init
    Write-Host "✅ Reflex inicializado" -ForegroundColor Green
} catch {
    Write-Host "⚠️  Error inicializando Reflex (puede ser normal si ya está inicializado)" -ForegroundColor Yellow
}

# Resumen
Write-Host "`n" -NoNewline
Write-Host "="*76 -ForegroundColor Cyan
Write-Host " ✅ INSTALACIÓN COMPLETADA" -ForegroundColor Green
Write-Host "="*76 -ForegroundColor Cyan

Write-Host "`nPara ejecutar la aplicación:" -ForegroundColor White
Write-Host "  1. Activar entorno virtual:" -ForegroundColor Gray
Write-Host "     .\venv\Scripts\Activate.ps1" -ForegroundColor Cyan
Write-Host "  2. Ejecutar Reflex:" -ForegroundColor Gray
Write-Host "     reflex run" -ForegroundColor Cyan
Write-Host "`n  Acceder a: http://localhost:3000" -ForegroundColor Yellow

Write-Host "`nDocumentación:" -ForegroundColor White
Write-Host "  - README.md          → Guía completa" -ForegroundColor Gray
Write-Host "  - INICIO_RAPIDO.md   → Comandos básicos" -ForegroundColor Gray
Write-Host "  - EVALUACION.md      → Análisis técnico" -ForegroundColor Gray

Write-Host "`n"
