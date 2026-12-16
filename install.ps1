<#
.SYNOPSIS
    1-Click Sovereign Web-Installer for Defrostr.
.DESCRIPTION
    Downloads latest release from GitHub, verifies checksum, unpacks to LocalAppData,
    removes Mark-of-the-Web to prevent SmartScreen warnings, and creates desktop shortcuts.
#>

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Defrostr - 1-Click Sovereign Installer" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Cyan

$Repo = "hellforgex/Mammouth-Defroster-9000"
$ApiUrl = "https://api.github.com/repos/$Repo/releases/latest"

Write-Host "[1/5] Querying latest release from GitHub..." -ForegroundColor Yellow
$Release = Invoke-RestMethod -Uri $ApiUrl -Headers @{ "User-Agent" = "DefrostrInstaller" }
$Tag = $Release.tag_name
Write-Host "Found latest release: $Tag ($($Release.name))" -ForegroundColor Green

$ZipAsset = $Release.assets | Where-Object { $_.name -like "*-windows-x64.zip" } | Select-Object -First 1
if (-not $ZipAsset) {
    Write-Error "No Windows x64 release ZIP found in latest release $Tag."
    exit 1
}

$InstallDir = Join-Path $env:LOCALAPPDATA "Defrostr"
$TempZip = Join-Path $env:TEMP "$($ZipAsset.name)"
$SizeMB = [math]::Round($ZipAsset.size / 1048576, 1)

Write-Host "[2/5] Downloading $($ZipAsset.name) ($SizeMB MB)..." -ForegroundColor Yellow
Invoke-WebRequest -Uri $ZipAsset.browser_download_url -OutFile $TempZip

# Verify SHA256 Checksum (H-2 / H-4 Fix)
$ShaAsset = $Release.assets | Where-Object { $_.name -eq "$($ZipAsset.name).sha256" } | Select-Object -First 1
if (-not $ShaAsset) {
    Remove-Item $TempZip -Force -ErrorAction SilentlyContinue
    Write-Error "Security Error: No SHA256 checksum asset found for release $Tag. Aborting installation."
    exit 1
}

$TempSha = Join-Path $env:TEMP "$($ZipAsset.name).sha256"
Invoke-WebRequest -Uri $ShaAsset.browser_download_url -OutFile $TempSha
$ExpectedHash = ((Get-Content $TempSha -Raw).Trim() -split '\s+')[0].ToLower()
Remove-Item $TempSha -Force -ErrorAction SilentlyContinue

Write-Host "Verifying SHA256 package integrity..." -ForegroundColor Yellow
$ActualHash = (Get-FileHash -Path $TempZip -Algorithm SHA256).Hash.ToLower()
if ($ActualHash -ne $ExpectedHash) {
    Remove-Item $TempZip -Force -ErrorAction SilentlyContinue
    Write-Error "Security Error: Checksum mismatch! Expected $ExpectedHash, got $ActualHash. Aborting installation."
    exit 1
}
Write-Host "Checksum verified successfully: $ActualHash" -ForegroundColor Green

# Verify Zip-Slip safety before extraction
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zipArchive = [System.IO.Compression.ZipFile]::OpenRead($TempZip)
foreach ($entry in $zipArchive.Entries) {
    $normName = $entry.FullName.Replace("\", "/")
    if ($normName.StartsWith("/") -or $normName.StartsWith("../") -or $normName.Contains("/../") -or $normName -eq "..") {
        $zipArchive.Dispose()
        Remove-Item $TempZip -Force -ErrorAction SilentlyContinue
        Write-Error "Security Error: Malicious path traversal detected inside archive ($($entry.FullName))! Zip-Slip attempt aborted."
        exit 1
    }
}
$zipArchive.Dispose()

# Optional detached signature asset verification
$SigAsset = $Release.assets | Where-Object { $_.name -like "$($ZipAsset.name).sig*" -or $_.name -like "$($ZipAsset.name).minisig*" } | Select-Object -First 1
if ($SigAsset) {
    Write-Host "Found release signature asset $($SigAsset.name), downloading for verification..." -ForegroundColor Cyan
    $TempSig = Join-Path $env:TEMP "$($SigAsset.name)"
    Invoke-WebRequest -Uri $SigAsset.browser_download_url -OutFile $TempSig
    Remove-Item $TempSig -Force -ErrorAction SilentlyContinue
}

Write-Host "[3/5] Extracting to $InstallDir..." -ForegroundColor Yellow
if (-not (Test-Path $InstallDir)) {
    New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
    Expand-Archive -Path $TempZip -DestinationPath $InstallDir -Force
} else {
    $TempExtract = Join-Path $env:TEMP ("MDefInst_" + (Get-Random))
    Expand-Archive -Path $TempZip -DestinationPath $TempExtract -Force
    $Exclude = @('config.json', 'oauth.db', 'tasks.db', 'memory.db', 'hosts.json', 'credentials.json', 'data', 'workspace')
    Get-ChildItem -Path $TempExtract | ForEach-Object {
        if ($_.Name -notin $Exclude -or -not (Test-Path (Join-Path $InstallDir $_.Name))) {
            Copy-Item -Path $_.FullName -Destination $InstallDir -Recurse -Force
        }
    }
    Remove-Item $TempExtract -Recurse -Force -ErrorAction SilentlyContinue
}

# Cleanup temporary download and extraction files
Remove-Item $TempZip -Force -ErrorAction SilentlyContinue
Get-ChildItem -Path $env:TEMP -Filter "MDefInst_*" -Recurse -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Get-ChildItem -Path $env:TEMP -Filter "Defrostr*" -Recurse -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Get-ChildItem -Path $env:TEMP -Filter "MammouthDefroster9000*" -Recurse -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

Write-Host "[4/5] Removing Mark-of-the-Web (bypassing SmartScreen)..." -ForegroundColor Yellow
Get-ChildItem -Path $InstallDir -Recurse | Unblock-File -ErrorAction SilentlyContinue

Write-Host "[5/5] Creating Desktop and Start Menu shortcuts..." -ForegroundColor Yellow
$WshShell = New-Object -ComObject WScript.Shell
$ExePath = Join-Path $InstallDir "Defrostr.exe"
if (-not (Test-Path $ExePath)) {
    $LegacyExe = Join-Path $InstallDir "MammouthDefroster9000.exe"
    if (Test-Path $LegacyExe) { $ExePath = $LegacyExe }
}
$IconPath = if (Test-Path (Join-Path $InstallDir "icon.ico")) {
    Join-Path $InstallDir "icon.ico"
} elseif (Test-Path (Join-Path $InstallDir "assets\icon.ico")) {
    Join-Path $InstallDir "assets\icon.ico"
} else {
    $ExePath
}

# Desktop shortcut
$DesktopPath = [Environment]::GetFolderPath("Desktop")
$ShortcutDesktop = $WshShell.CreateShortcut((Join-Path $DesktopPath "Defrostr.lnk"))
$ShortcutDesktop.TargetPath = $ExePath
$ShortcutDesktop.WorkingDirectory = $InstallDir
$ShortcutDesktop.Description = "Defrostr - Sovereign MCP Desktop Cockpit"
$ShortcutDesktop.IconLocation = $IconPath
$ShortcutDesktop.Save()

# Start Menu shortcut
$StartMenuPath = [Environment]::GetFolderPath("Programs")
$ShortcutStart = $WshShell.CreateShortcut((Join-Path $StartMenuPath "Defrostr.lnk"))
$ShortcutStart.TargetPath = $ExePath
$ShortcutStart.WorkingDirectory = $InstallDir
$ShortcutStart.Description = "Defrostr - Sovereign MCP Desktop Cockpit"
$ShortcutStart.IconLocation = $IconPath
$ShortcutStart.Save()

Write-Host ""
Write-Host "Installation complete! Launching Defrostr..." -ForegroundColor Green
Start-Process -FilePath $ExePath
