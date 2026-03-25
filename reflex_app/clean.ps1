<# ============================================================================
Script          : clean.ps1
Descripción     : Limpiar archivos de caché antes de ejecutar Reflex
Autor           : AI Agent / Oscar Fontana
Fecha           : 2026-02-19
Versión         : 1.0.0
Uso             : .\clean.ps1
============================================================================ #>

Write-Host "🧹 Limpiando cachés..."  -ForegroundColor Cyan

# Limpiar .web (Reflex genera frontend aquí)
if (Test-Path ".web") {
    Remove-Item -Recurse -Force ".web"
    Write-Host "✅ Eliminado .web/" -ForegroundColor Green
}

# Limpiar __pycache__
Get-ChildItem -Path "." -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
Write-Host "✅ Eliminados __pycache__/" -ForegroundColor Green

# Limpiar archivos .pyc
Get-ChildItem -Path "." -Recurse -File -Filter "*.pyc" | Remove-Item -Force
Write-Host "✅ Eliminados archivos .pyc" -ForegroundColor Green

Write-Host "`n✨ Limpieza completada. Ejecuta .\start.ps1 para iniciar la aplicación." -ForegroundColor Cyan
