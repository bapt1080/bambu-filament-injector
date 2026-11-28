# Bambu Filament Injector — per-user install (no administrator rights)
# Launched by Installer.cmd. Does not touch Bambu Studio or the printer.
param(
    [string]$ExtensionId = 'lffegheepcpkmcjjidmgldlhdajpalcm',
    [switch]$NoPause,
    [switch]$NoBrowser,
    [switch]$TestMode   # non-Windows tests: skip registry and self-test
)
$ErrorActionPreference = 'Stop'
$HostName   = 'com.bapt.bambu_filament_injector'
$PyZipName  = 'python-3.14.10-embed-amd64.zip'
$PyZipSha   = '90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159'
$Root = Split-Path -Parent $PSScriptRoot
$Dest = Join-Path $env:LOCALAPPDATA 'BambuFilamentInjector'

function Say($msg, $color) { if ($color) { Write-Host $msg -ForegroundColor $color } else { Write-Host $msg } }
function Write-Utf8NoBom($path, $text) { [System.IO.File]::WriteAllText($path, $text, (New-Object System.Text.UTF8Encoding($false))) }
function Done($code) { if (-not $NoPause) { Write-Host ''; Read-Host 'Appuie sur Entrée pour fermer' | Out-Null }; exit $code }

try {
    Say '=== Bambu Filament Injector : installation ===' Cyan
    if ($ExtensionId -notmatch '^[a-p]{32}$') { throw "Identifiant d'extension invalide : $ExtensionId" }
    foreach ($p in @('host\bambu_host.py', 'host\bambu_core.py', 'host\studio_win.py', 'extension\manifest.json', "vendor\$PyZipName")) {
        if (-not (Test-Path (Join-Path $Root $p))) { throw "Fichier manquant dans le dossier téléchargé : $p (décompresse tout le zip avant de lancer Installer.cmd)" }
    }
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null

    # 1) Official embedded Python (python.org), private to this tool: nothing is installed on the system.
    $pyDir = Join-Path $Dest 'python'
    $pyExe = Join-Path $pyDir 'python.exe'
    $stamp = Join-Path $pyDir 'bfi-python-version.txt'
    if (-not (Test-Path $pyExe) -or -not (Test-Path $stamp) -or ((Get-Content $stamp -Raw).Trim() -ne $PyZipName)) {
        Say '1/4 Python embarqué...'
        $zip = Join-Path $Root "vendor\$PyZipName"
        $sha = (Get-FileHash -Algorithm SHA256 -Path $zip).Hash.ToLower()
        if ($sha -ne $PyZipSha) { throw "Empreinte SHA-256 inattendue pour $PyZipName" }
        if (Test-Path $pyDir) { Remove-Item -Recurse -Force $pyDir }
        Expand-Archive -Path $zip -DestinationPath $pyDir -Force
        Write-Utf8NoBom $stamp $PyZipName
    } else { Say '1/4 Python embarqué déjà présent.' }

    # 2) Helper + extension (stable copy for “Load unpacked”)
    Say '2/4 Copie des fichiers...'
    foreach ($d in @('host', 'extension')) {
        $t = Join-Path $Dest $d
        if (Test-Path $t) { Remove-Item -Recurse -Force $t }
        Copy-Item -Recurse -Force (Join-Path $Root $d) $t
    }
    if (-not $TestMode) { Get-ChildItem -Path $Dest -Recurse -File | Unblock-File }  # clear the “downloaded from the Internet” mark
    $runner = Join-Path $Dest 'run_host.cmd'
    Write-Utf8NoBom $runner "@echo off`r`n`"%~dp0python\python.exe`" -I -s -B `"%~dp0host\bambu_host.py`" %*`r`n"

    # 3) Register the native-messaging host with Chrome (and Edge / Brave if present)
    Say '3/4 Déclaration auprès de Chrome...'
    $manifestPath = Join-Path $Dest "$HostName.json"
    $manifest = [ordered]@{
        name            = $HostName
        description     = 'Bambu Filament Injector - écrit les presets filament de Bambu Studio'
        path            = $runner
        type            = 'stdio'
        allowed_origins = @("chrome-extension://$ExtensionId/")
    }
    Write-Utf8NoBom $manifestPath ($manifest | ConvertTo-Json -Depth 4)
    $keys = @(
        "HKCU:\Software\Google\Chrome\NativeMessagingHosts\$HostName",
        "HKCU:\Software\Microsoft\Edge\NativeMessagingHosts\$HostName",
        "HKCU:\Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\$HostName"
    )
    foreach ($k in $keys) {
        if ($TestMode) { continue }
        New-Item -Path $k -Force | Out-Null
        Set-Item -Path $k -Value $manifestPath
    }

    # 4) Host self-test
    Say '4/4 Test...'
    if ($TestMode) { Say 'TestMode : terminé sans auto-test.'; exit 0 }
    $out = & $pyExe -I -s -B (Join-Path $Dest 'host\bambu_host.py') --selftest | Out-String
    $info = $out | ConvertFrom-Json
    if (-not $info.ok) { throw "Le test de l'hôte a échoué : $out" }
    Say ("   Python {0} OK. Dossier Bambu Studio : {1}" -f $info.python, $info.studio_dir) Green
    if (-not $info.system_found) { Say '   (Profils Bambu Studio introuvables : lance Bambu Studio une fois avant la 1re injection.)' Yellow }

    $extDir = Join-Path $Dest 'extension'
    try { Set-Clipboard -Value $extDir } catch { }
    Say ''
    Say '=== Programme installé. Dernière étape : ajouter l''extension dans Chrome (une seule fois) ===' Cyan
    Say ' a) Chrome va s''ouvrir sur chrome://extensions'
    Say ' b) Active « Mode développeur » (interrupteur en haut à droite)'
    Say ' c) Clique « Charger l''extension non empaquetée » et choisis ce dossier'
    Say "    $extDir" Yellow
    Say '    (le chemin est déjà copié : colle-le avec Ctrl+V dans la barre d''adresse de la fenêtre)'
    Say ' d) Épingle l''extension (icône puzzle > punaise). C''est fini.'
    Say "Si l'extension était déjà chargée : clique simplement sur la flèche « Recharger » de sa carte."
    if (-not $NoBrowser) {
        $chrome = $null
        foreach ($rk in @('HKCU:\Software\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe', 'HKLM:\Software\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe')) {
            if (Test-Path $rk) { $chrome = (Get-ItemProperty $rk).'(default)'; if ($chrome) { break } }
        }
        if ($chrome -and (Test-Path $chrome)) { Start-Process -FilePath $chrome -ArgumentList 'chrome://extensions/' }
        else { Say 'Chrome introuvable automatiquement : ouvre chrome://extensions toi-même.' Yellow }
    }
    Done 0
} catch {
    Say ('ERREUR : ' + $_.Exception.Message) Red
    Done 1
}
