#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Registra vpn_watchdog_forticlient.py como Tarea Programada de Windows.
    Se ejecuta al iniciar sesión, en segundo plano (sin ventana), y se
    reinicia automáticamente si falla.

.NOTES
    Requiere ejecutar como Administrador.
    Las variables de entorno (VPN_USER, VPN_PASS, etc.) deben estar
    configuradas en el perfil del usuario antes de correr este script.
#>

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# ── Configuración ──────────────────────────────────────────────────────────
$TASK_NAME   = "VPN_Watchdog_FortiClient"
$SCRIPT_PATH = "C:\Ciencia de Datos\SnowFlake_local\vpn_watchdog_forticlient.py"
$WORK_DIR    = "C:\Ciencia de Datos\SnowFlake_local"
$LOG_FILE    = "C:\Ciencia de Datos\SnowFlake_local\watchdog_vpn.log"

# Busca pythonw.exe (Python sin ventana de consola)
$PYTHON_EXE = (Get-Command "pythonw.exe" -ErrorAction SilentlyContinue)?.Source
if (-not $PYTHON_EXE) {
    # Fallback: python.exe normal
    $PYTHON_EXE = (Get-Command "python.exe" -ErrorAction SilentlyContinue)?.Source
}
if (-not $PYTHON_EXE) {
    Write-Error "No se encontró pythonw.exe ni python.exe en el PATH. Verifica la instalación de Python."
    exit 1
}

Write-Host "Python encontrado: $PYTHON_EXE" -ForegroundColor Cyan

# ── Verificar que el script existe ─────────────────────────────────────────
if (-not (Test-Path $SCRIPT_PATH)) {
    Write-Error "No se encontró el script: $SCRIPT_PATH"
    exit 1
}

# ── Eliminar tarea previa si existe ────────────────────────────────────────
$existing = Get-ScheduledTask -TaskName $TASK_NAME -ErrorAction SilentlyContinue
if ($existing) {
    Write-Host "Eliminando tarea existente '$TASK_NAME'..." -ForegroundColor Yellow
    Unregister-ScheduledTask -TaskName $TASK_NAME -Confirm:$false
}

# ── Definir acción ─────────────────────────────────────────────────────────
# Redirige stdout+stderr al log para poder diagnosticar problemas
$ARGS_STR = "`"$SCRIPT_PATH`" >> `"$LOG_FILE`" 2>&1"

$action = New-ScheduledTaskAction `
    -Execute    $PYTHON_EXE `
    -Argument   $ARGS_STR `
    -WorkingDirectory $WORK_DIR

# ── Trigger: al iniciar sesión del usuario actual ──────────────────────────
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME

# ── Configuración de la tarea ──────────────────────────────────────────────
$settings = New-ScheduledTaskSettingsSet `
    -ExecutionTimeLimit     (New-TimeSpan -Days 0)  `  # Sin límite de tiempo
    -RestartCount           10                       `  # Reintentos si falla
    -RestartInterval        (New-TimeSpan -Minutes 2) ` # Espera entre reintentos
    -MultipleInstances      IgnoreNew               `  # No lanzar segunda instancia
    -StartWhenAvailable                             `  # Iniciar aunque se haya perdido el trigger
    -RunOnlyIfNetworkAvailable:$false                   # Correr aunque no haya red

# Principal: usuario actual, sin necesidad de contraseña en UI
$principal = New-ScheduledTaskPrincipal `
    -UserId    $env:USERNAME `
    -LogonType Interactive `
    -RunLevel  Highest

# ── Registrar tarea ────────────────────────────────────────────────────────
$task = Register-ScheduledTask `
    -TaskName   $TASK_NAME `
    -Action     $action `
    -Trigger    $trigger `
    -Settings   $settings `
    -Principal  $principal `
    -Description "Watchdog VPN FortiClient — reconecta automáticamente si se cae la VPN" `
    -Force

Write-Host ""
Write-Host "✔  Tarea '$TASK_NAME' registrada correctamente." -ForegroundColor Green
Write-Host "   Trigger  : Al iniciar sesión ($($env:USERNAME))" -ForegroundColor Gray
Write-Host "   Ejecuta  : $PYTHON_EXE" -ForegroundColor Gray
Write-Host "   Script   : $SCRIPT_PATH" -ForegroundColor Gray
Write-Host "   Log      : $LOG_FILE" -ForegroundColor Gray
Write-Host ""

# ── Iniciar la tarea ahora mismo (sin esperar al próximo login) ────────────
$resp = Read-Host "¿Iniciar el watchdog ahora? [S/n]"
if ($resp -notmatch "^[Nn]") {
    Start-ScheduledTask -TaskName $TASK_NAME
    Start-Sleep -Seconds 2
    $state = (Get-ScheduledTask -TaskName $TASK_NAME).State
    Write-Host "Estado de la tarea: $state" -ForegroundColor Cyan
}

Write-Host ""
Write-Host "Para gestionar la tarea:" -ForegroundColor DarkGray
Write-Host "  Ver estado : Get-ScheduledTask -TaskName '$TASK_NAME'" -ForegroundColor DarkGray
Write-Host "  Detener    : Stop-ScheduledTask  -TaskName '$TASK_NAME'" -ForegroundColor DarkGray
Write-Host "  Eliminar   : .\desinstalar_watchdog_vpn.ps1" -ForegroundColor DarkGray
Write-Host "  Ver log    : Get-Content '$LOG_FILE' -Tail 50 -Wait" -ForegroundColor DarkGray
