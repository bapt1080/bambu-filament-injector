# Bambu Filament Injector — uninstall. Keeps backups and the log unless -All is passed.
# Does not delete any Bambu Studio preset.
param([switch]$All, [switch]$NoPause)
$ErrorActionPreference = 'Stop'
$HostName = 'com.bapt.bambu_filament_injector'
$Dest = Join-Path $env:LOCALAPPDATA 'BambuFilamentInjector'
try {
    foreach ($k in @("HKCU:\Software\Google\Chrome\NativeMessagingHosts\$HostName",
                     "HKCU:\Software\Microsoft\Edge\NativeMessagingHosts\$HostName",
                     "HKCU:\Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\$HostName")) {
        if (Test-Path $k) { Remove-Item -Path $k -Force }
    }
    if (Test-Path $Dest) {
        if ($All) { Remove-Item -Recurse -Force $Dest }
        else {
            foreach ($d in @('host', 'python', 'extension', 'run_host.cmd', "$HostName.json")) {
                $p = Join-Path $Dest $d
                if (Test-Path $p) { Remove-Item -Recurse -Force $p }
            }
        }
    }
    Write-Host 'Désinstallé. Retire aussi l''extension dans chrome://extensions (bouton Supprimer).' -ForegroundColor Green
    if (-not $All) { Write-Host "Sauvegardes conservées dans $Dest\backups" }
} catch { Write-Host ('ERREUR : ' + $_.Exception.Message) -ForegroundColor Red }
if (-not $NoPause) { Read-Host 'Appuie sur Entrée pour fermer' | Out-Null }
