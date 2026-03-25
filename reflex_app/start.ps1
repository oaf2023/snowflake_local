<# ============================================================================
Script          : start.ps1
Descripción     : Script de inicio rápido para Reflex App
Autor           : AI Agent / Oscar Fontana
Fecha           : 2026-02-19
Versión         : 1.0.0
Uso             : .\start.ps1
============================================================================ #>

Write-Host "🚀 Iniciando Reflex App..." -ForegroundColor Cyan

# Verificar que estamos en el directorio correcto
if (-not (Test-Path "etl\etl.py")) {
    Write-Host "❌ Error: Este script debe ejecutarse desde el directorio reflex_app" -ForegroundColor Red
    exit 1
}

# Verificar que existe el entorno virtual
if (-not (Test-Path "venv\Scripts\Activate.ps1")) {
    Write-Host "❌ Error: No se encontró el entorno virtual. Ejecuta primero:" -ForegroundColor Red
    Write-Host "   py -3.11 -m venv venv" -ForegroundColor Yellow
    exit 1
}

# Activar entorno virtual
Write-Host "📦 Activando entorno virtual Python 3.11..." -ForegroundColor Green
.\venv\Scripts\Activate.ps1

# Verificar versión de Python
$pythonVersion = python --version
Write-Host "✅ $pythonVersion" -ForegroundColor Green

# Ejecutar aplicación
Write-Host "🌟 Ejecutando Reflex..." -ForegroundColor Cyan
Write-Host "   Frontend: http://localhost:3000" -ForegroundColor Yellow
Write-Host "   Backend: http://localhost:8000" -ForegroundColor Yellow
Write-Host ""

reflex run
