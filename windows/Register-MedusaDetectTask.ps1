<#
.SYNOPSIS
    Avvia MEDUSA Detect (il collector) a ogni accesso a Windows.

.DESCRIPTION
    Crea l'attivita' pianificata "MEDUSA Detect - Login" che esegue
    `pythonw.exe -m core.detect` dalla cartella del progetto, senza finestra.
    Il collector scrive in %USERPROFILE%\.medusa\detect.sqlite3, lo stesso
    archivio letto dalla scheda Eventi del widget.

    Parte all'accesso dell'utente, non prima: per un avvio prima del login
    serve un servizio (vedi windows\README.md).

.PARAMETER ProjectPath
    Cartella del progetto (quella con la cartella core). Default: la cartella
    sopra questo script.

.PARAMETER PythonW
    Percorso di pythonw.exe. Default: quello della virtualenv .venv o venv
    dentro la cartella del progetto.

.PARAMETER Force
    Sostituisce un'attivita' con lo stesso nome, se esiste.

.PARAMETER Start
    Avvia subito l'attivita' dopo averla creata.

.EXAMPLE
    .\windows\Register-MedusaDetectTask.ps1 -Start
#>
[CmdletBinding()]
param(
    [string]$TaskName = 'MEDUSA Detect - Login',
    [string]$ProjectPath = (Split-Path -Parent $PSScriptRoot),
    [string]$PythonW,
    [switch]$Force,
    [switch]$Start
)

$ErrorActionPreference = 'Stop'

$ProjectPath = (Resolve-Path -LiteralPath $ProjectPath).Path
if (-not (Test-Path -LiteralPath (Join-Path $ProjectPath 'core\detect.py') -PathType Leaf)) {
    throw "core\detect.py non trovato in: $ProjectPath"
}

if (-not $PythonW) {
    foreach ($name in '.venv', 'venv') {
        $candidate = Join-Path $ProjectPath "$name\Scripts\pythonw.exe"
        if (Test-Path -LiteralPath $candidate -PathType Leaf) { $PythonW = $candidate; break }
    }
}
if (-not $PythonW -or -not (Test-Path -LiteralPath $PythonW -PathType Leaf)) {
    throw 'pythonw.exe non trovato. Crea la virtualenv (.venv) oppure passa -PythonW <percorso>.'
}
$PythonW = (Resolve-Path -LiteralPath $PythonW).Path

$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existing -and -not $Force) {
    throw "L'attivita' '$TaskName' esiste gia'. Usa -Force per sostituirla."
}

if ($existing) {
    # Ferma l'istanza in corso, altrimenti resterebbe attiva accanto a quella nuova
    # e ogni porta verrebbe registrata due volte.
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
}

$user = "$env:USERDOMAIN\$env:USERNAME"
$action = New-ScheduledTaskAction -Execute $PythonW -Argument '-m core.detect' -WorkingDirectory $ProjectPath
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
# ExecutionTimeLimit zero = nessun limite: di default Windows ferma le attivita' dopo 72 ore.
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) `
    -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited

try {
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
        -Settings $settings -Principal $principal -Force:$Force `
        -Description 'MEDUSA Detect: raccoglie eventi di rete e di Microsoft Defender in SQLite.' | Out-Null
} catch [System.UnauthorizedAccessException] {
    throw "Accesso negato. Riprova da un PowerShell avviato come amministratore. ($_)"
}

Write-Host "Attivita' '$TaskName' creata per $user."
Write-Host "  Programma : $PythonW -m core.detect"
Write-Host "  Cartella  : $ProjectPath"
Write-Host "  Archivio  : $env:USERPROFILE\.medusa\detect.sqlite3"

if ($Start) {
    Start-ScheduledTask -TaskName $TaskName
    Start-Sleep -Seconds 2
    Get-ScheduledTask -TaskName $TaskName | Select-Object TaskName, State
}
