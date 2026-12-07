<#
.SYNOPSIS
    Rimuove l'attivita' pianificata di MEDUSA Detect.

.DESCRIPTION
    Ferma e cancella l'attivita'. NON cancella l'archivio degli eventi
    (%USERPROFILE%\.medusa\detect.sqlite3): per quello usa -RemoveData.

.EXAMPLE
    .\windows\Unregister-MedusaDetectTask.ps1
#>
[CmdletBinding()]
param(
    [string]$TaskName = 'MEDUSA Detect - Login',
    [switch]$RemoveData
)

$ErrorActionPreference = 'Stop'

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Attivita' '$TaskName' rimossa."
} else {
    Write-Host "Nessuna attivita' chiamata '$TaskName'."
}

if ($RemoveData) {
    $data = Join-Path $env:USERPROFILE '.medusa'
    if (Test-Path -LiteralPath $data) {
        Remove-Item -LiteralPath $data -Recurse -Force
        Write-Host "Archivio cancellato: $data"
    }
} else {
    Write-Host "Archivio degli eventi lasciato in: $env:USERPROFILE\.medusa"
}
