#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Detiene y elimina la Tarea Programada del VPN Watchdog FortiClient.
#>

$TASK_NAME = "VPN_Watchdog_FortiClient"

$task = Get-ScheduledTask -TaskName $TASK_NAME -ErrorAction SilentlyContinue
if (-not $task) {
    Write-Host "La tarea '$TASK_NAME' no existe." -ForegroundColor Yellow
    exit 0
}

# Detener si está corriendo
if ($task.State -eq "Running") {
    Write-Host "Deteniendo tarea '$TASK_NAME'..." -ForegroundColor Yellow
    Stop-ScheduledTask -TaskName $TASK_NAME
    Start-Sleep -Seconds 2
}

Unregister-ScheduledTask -TaskName $TASK_NAME -Confirm:$false
Write-Host "✔  Tarea '$TASK_NAME' eliminada." -ForegroundColor Green
