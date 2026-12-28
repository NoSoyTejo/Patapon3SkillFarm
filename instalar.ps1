#requires -Version 5.1
[CmdletBinding()]
param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "AutoFarmPatapon3"),
    [switch]$BuildExe,
    [switch]$BuildSetup,
    [switch]$SkipVigem,
    [switch]$SkipPythonInstall,
    [bool]$Launch = $true,
    [switch]$Silent,
    [string]$Repo = ""
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Write-Paso([string]$msg) {
    Write-Host ""
    Write-Host "[*] $msg" -ForegroundColor Cyan
}

function Write-Ok([string]$msg) {
    Write-Host "  [OK] $msg" -ForegroundColor Green
}

function Write-Aviso([string]$msg) {
    Write-Host "  [!] $msg" -ForegroundColor Yellow
}

function Refresh-EnvPath {
    $machine = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $user = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = @($machine, $user) -join ";"
}

function Find-PythonCmd {
    $candidatos = @(
        @{ Cmd = "py"; Args = @("-3") },
        @{ Cmd = "python"; Args = @() },
        @{ Cmd = "python3"; Args = @() }
    )
    $localDirs = Get-ChildItem -Path (Join-Path $env:LOCALAPPDATA "Programs\Python") -Directory -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending
    foreach ($d in $localDirs) {
        $exe = Join-Path $d.FullName "python.exe"
        if (Test-Path $exe) {
            $candidatos += @{ Cmd = $exe; Args = @() }
        }
    }

    foreach ($c in $candidatos) {
        try {
            $argsVer = @() + $c.Args + @("-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
            $out = & $c.Cmd @argsVer 2>$null
            if ($LASTEXITCODE -eq 0 -and $out) {
                $parts = ($out.Trim()).Split(".")
                if ($parts.Count -ge 2) {
                    $maj = [int]$parts[0]
                    $min = [int]$parts[1]
                    if ($maj -gt 3 -or ($maj -eq 3 -and $min -ge 10)) {
                        return $c
                    }
                }
            }
        } catch {
            continue
        }
    }
    return $null
}

function Detect-GitHubRepo([string]$rootDir, [string]$explicitRepo) {
    if ($explicitRepo -and $explicitRepo -match '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$') {
        return $explicitRepo.Trim()
    }
    $gitCfg = Join-Path $rootDir ".git\config"
    if (Test-Path $gitCfg) {
        $raw = Get-Content -Raw -Encoding UTF8 $gitCfg -ErrorAction SilentlyContinue
        if ($raw -match 'github\.com[:/]([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?\s*$') {
            return $Matches[1].Trim()
        }
        $lines = Get-Content -Encoding UTF8 $gitCfg -ErrorAction SilentlyContinue
        foreach ($line in $lines) {
            if ($line -match 'github\.com[:/]([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?(?:\s|$)') {
                return $Matches[1].Trim()
            }
        }
    }
    return ""
}

function Test-ViGEmBusInstalled {
    $drv = Join-Path $env:SystemRoot "System32\drivers\ViGEmBus.sys"
    if (Test-Path $drv) { return $true }
    try {
        $q = & sc.exe query ViGEmBus 2>$null
        if ($LASTEXITCODE -eq 0 -and ($q -join "`n") -match "ViGEmBus") {
            return $true
        }
    } catch {}
    return $false
}

function Install-ViGEmBusLatest {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $headers = @{ "Accept" = "application/vnd.github+json"; "User-Agent" = "AutoFarm-Patapon3-Setup" }
    $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/nefarius/ViGEmBus/releases/latest" -Headers $headers -TimeoutSec 15
    $asset = $rel.assets | Where-Object { $_.name -match '\.exe$' } | Select-Object -First 1
    if (-not $asset -or -not $asset.browser_download_url) {
        throw "No se encontró el instalador .exe en la release de ViGEmBus."
    }
    $dlUrl = [string]$asset.browser_download_url
    if ($dlUrl -notmatch '^https://(github\.com|objects\.githubusercontent\.com|release-assets\.githubusercontent\.com|github-releases\.githubusercontent\.com)/') {
        throw "URL de ViGEmBus no permitida: $dlUrl"
    }
    $safeName = [System.IO.Path]::GetFileName([string]$asset.name)
    if (-not $safeName) { $safeName = "ViGEmBusSetup.exe" }
    $tmp = Join-Path $env:TEMP $safeName
    Write-Host "  Descargando $safeName..." -ForegroundColor Gray
    Invoke-WebRequest -Uri $dlUrl -OutFile $tmp -UseBasicParsing -TimeoutSec 60
    Start-Process -FilePath $tmp -ArgumentList "/quiet", "/norestart" -Wait
    Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
}

function New-ShortcutLnk([string]$lnkPath, [string]$targetPath, [string]$arguments, [string]$workDir, [string]$iconPath, [string]$desc) {
    $wsh = New-Object -ComObject WScript.Shell
    $sc = $wsh.CreateShortcut($lnkPath)
    $sc.TargetPath = $targetPath
    if ($arguments) { $sc.Arguments = $arguments }
    $sc.WorkingDirectory = $workDir
    if ($iconPath -and (Test-Path $iconPath)) { $sc.IconLocation = "$iconPath,0" }
    $sc.Description = $desc
    $sc.Save()
}

$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$AppSrcDir = Join-Path $RepoRoot "App_Windows"
$MainPy = Join-Path $AppSrcDir "autofarm_patapon.py"
$ReqFile = Join-Path $AppSrcDir "requirements.txt"

if (-not (Test-Path $MainPy)) {
    throw "No se encontró App_Windows\autofarm_patapon.py junto a este instalador."
}

$AppVersion = "5.3"
$rawPy = Get-Content -Raw -Encoding UTF8 $MainPy
if ($rawPy -match 'VERSION\s*=\s*"([^"]+)"') {
    $AppVersion = $Matches[1].Trim()
}

Write-Host "============================================================" -ForegroundColor DarkYellow
Write-Host "  Instalador Automático - Auto-farm Patapon 3 DXD v$AppVersion" -ForegroundColor Yellow
Write-Host "  Carpeta destino: $InstallDir" -ForegroundColor Gray
Write-Host "============================================================" -ForegroundColor DarkYellow

if ($BuildSetup) { $BuildExe = $true }

# 1. Verificar / Instalar Python 3.10+
Write-Paso "1/6 Comprobando Python 3.10+..."
$py = Find-PythonCmd
if (-not $py -and -not $SkipPythonInstall) {
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget) {
        $hacer = $Silent
        if (-not $Silent) {
            $resp = Read-Host "  No se detectó Python 3.10+. ¿Instalar Python 3.11 automáticamente con winget? [S/n]"
            $hacer = ([string]::IsNullOrWhiteSpace($resp) -or $resp -match '^[sSyY]')
        }
        if ($hacer) {
            Write-Host "  Instalando Python 3.11 vía winget..." -ForegroundColor Gray
            & winget install -e --id Python.Python.3.11 --silent --accept-package-agreements --accept-source-agreements
            Refresh-EnvPath
            $py = Find-PythonCmd
        }
    }
}
if (-not $py) {
    throw "Se requiere Python 3.10 o superior con tcl/tk. Descárgalo desde https://www.python.org/downloads/ y marca 'Add Python to PATH'."
}
$pyVerOut = & $py.Cmd @($py.Args + @("-c", "import sys, tkinter; print(sys.version.split()[0])")) 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "Python está instalado pero falta el módulo 'tkinter' (tcl/tk). Reinstala Python marcando 'tcl/tk and IDLE'."
}
Write-Ok "Python $($pyVerOut.Trim()) con tkinter detectado."

# 2. Instalar dependencias Python
Write-Paso "2/6 Instalando dependencias necesarias..."
& $py.Cmd @($py.Args + @("-m", "pip", "install", "--quiet", "--upgrade", "pip"))
& $py.Cmd @($py.Args + @("-m", "pip", "install", "--upgrade", "-r", $ReqFile))
if ($LASTEXITCODE -ne 0) {
    throw "Falló la instalación de dependencias desde requirements.txt."
}
Write-Ok "Dependencias instaladas correctamente."

# 3. Verificar driver ViGEmBus (opcional si se usa Solo ventana PPSSPP)
Write-Paso "3/6 Verificando driver ViGEmBus (mando virtual Xbox 360)..."
if ($SkipVigem) {
    Write-Aviso "Comprobación de ViGEmBus omitida (-SkipVigem). Modo 'Solo ventana PPSSPP' disponible."
} elseif (Test-ViGEmBusInstalled) {
    Write-Ok "ViGEmBus ya está instalado en el sistema."
} else {
    Write-Aviso "ViGEmBus no detectado (necesario solo para mando virtual Xbox; 'Solo ventana PPSSPP' no lo requiere)."
    $instVigem = $false
    if (-not $Silent) {
        $respV = Read-Host "  ¿Deseas descargar e instalar ViGEmBus ahora? [s/N]"
        $instVigem = ($respV -match '^[sSyY]')
    }
    if ($instVigem) {
        try {
            Install-ViGEmBusLatest
            Write-Ok "ViGEmBus instalado."
        } catch {
            Write-Aviso "No se pudo instalar ViGEmBus automáticamente: $($_.Exception.Message)"
            Write-Aviso "Puedes usar el modo 'Solo ventana PPSSPP' o instalarlo luego desde https://github.com/nefarius/ViGEmBus/releases/latest"
        }
    }
}

# 4. Compilación opcional de .exe / Setup
$BuiltExePath = Join-Path $AppSrcDir "AutoFarm_Patapon.exe"
if ($BuildExe) {
    Write-Paso "4/6 Compilando AutoFarm_Patapon.exe portable..."
    & $py.Cmd @($py.Args + @("-m", "pip", "install", "--quiet", "--upgrade", "pyinstaller"))
    $vgDir = (& $py.Cmd @($py.Args + @("-c", "import os, vgamepad; print(os.path.dirname(vgamepad.__file__))"))).Trim()
    $vgX64 = Join-Path $vgDir "win\vigem\client\x64\ViGEmClient.dll"
    $vgX86 = Join-Path $vgDir "win\vigem\client\x86\ViGEmClient.dll"
    $piArgs = @(
        "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed", "--optimize", "2",
        "--icon", "patapon_icon.ico",
        "--add-data", "patapon_icon.ico;.",
        "--collect-all", "vgamepad", "--collect-binaries", "vgamepad",
        "--collect-all", "pywin32", "--collect-all", "pyaudiowpatch",
        "--hidden-import", "keyboard",
        "--exclude-module", "matplotlib", "--exclude-module", "numpy", "--exclude-module", "pandas",
        "--exclude-module", "scipy", "--exclude-module", "PIL", "--exclude-module", "PyQt5",
        "--exclude-module", "PySide6", "--exclude-module", "IPython", "--exclude-module", "pytest"
    )
    if (Test-Path $vgX64) { $piArgs += @("--add-binary", "${vgX64};vgamepad\win\vigem\client\x64") }
    if (Test-Path $vgX86) { $piArgs += @("--add-binary", "${vgX86};vgamepad\win\vigem\client\x86") }
    $piArgs += @("--name", "AutoFarm_Patapon", "autofarm_patapon.py")

    Push-Location $AppSrcDir
    try {
        & $py.Cmd @($py.Args + $piArgs)
        if ($LASTEXITCODE -ne 0) { throw "PyInstaller falló al compilar AutoFarm_Patapon.exe." }
        $distExe = Join-Path $AppSrcDir "dist\AutoFarm_Patapon.exe"
        if (Test-Path $distExe) {
            Copy-Item -LiteralPath $distExe -Destination $BuiltExePath -Force
        }
        if ($BuildSetup) {
            $iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "${env:ProgramFiles}\Inno Setup 6\ISCC.exe") |
                Where-Object { Test-Path $_ } | Select-Object -First 1
            if ($iscc) {
                & $iscc "/DMyAppVersion=$AppVersion" "Instalador_Patapon.iss"
                Write-Ok "Instalador clásico generado en App_Windows\Output\Setup_AutoFarm_Patapon3_v$AppVersion.exe"
            } else {
                Write-Aviso "Inno Setup 6 no está instalado; se omitió Setup_AutoFarm_Patapon3_v$AppVersion.exe."
            }
        }
    } finally {
        Pop-Location
    }
    Write-Ok "Ejecutable portable listo: $BuiltExePath"
} else {
    Write-Paso "4/6 Omitiendo compilación .exe (usa -BuildExe si deseas generar .exe)."
}

# 5. Desplegar archivos en carpeta de instalación y configurar auto-actualización
Write-Paso "5/6 Instalando aplicación en $InstallDir..."
New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null

$archivosCopia = @(
    "autofarm_patapon.py",
    "AutoFarm_Patapon.pyw",
    "constants.py",
    "windows_api.py",
    "updates.py",
    "logging_utils.py",
    "app_theme.py",
    "modern_gui.py",
    "launch_modern.pyw",
    "patapon_icon.ico",
    "LEEME.txt",
    "requirements.txt"
)
foreach ($fn in $archivosCopia) {
    $src = Join-Path $AppSrcDir $fn
    if (Test-Path $src) {
        Copy-Item -LiteralPath $src -Destination (Join-Path $InstallDir $fn) -Force
    }
}
if (Test-Path $BuiltExePath) {
    Copy-Item -LiteralPath $BuiltExePath -Destination (Join-Path $InstallDir "AutoFarm_Patapon.exe") -Force
}

$repoSlug = Detect-GitHubRepo -rootDir $RepoRoot -explicitRepo $Repo
$cfgPath = Join-Path $InstallDir "autofarm_config.json"
$cfgObj = @{}
if (Test-Path $cfgPath) {
    try {
        $parsed = Get-Content -Raw -Encoding UTF8 $cfgPath | ConvertFrom-Json
        if ($parsed) {
            foreach ($prop in $parsed.PSObject.Properties) {
                $cfgObj[$prop.Name] = $prop.Value
            }
        }
    } catch {}
}
$cfgObj["buscar_actualizaciones"] = $true
$cfgObj["auto_actualizar"] = $true
if ($repoSlug) {
    $cfgObj["github_repo"] = $repoSlug
}
$cfgObj | ConvertTo-Json -Depth 6 | Set-Content -Path $cfgPath -Encoding UTF8
Write-Ok "Instalado en $InstallDir (auto-actualización activada$(if ($repoSlug) { ": $repoSlug" }))."

# 6. Crear accesos directos
Write-Paso "6/6 Creando accesos directos..."
$exeInstalado = Join-Path $InstallDir "AutoFarm_Patapon.exe"
$icoInstalado = Join-Path $InstallDir "patapon_icon.ico"
$pywInstalado = Join-Path $InstallDir "AutoFarm_Patapon.pyw"

if (Test-Path $exeInstalado) {
    $targetLnk = $exeInstalado
    $argsLnk = ""
} else {
    $pyExeDir = Split-Path -Parent ((& $py.Cmd @($py.Args + @("-c", "import sys; print(sys.executable)"))).Trim())
    $pywExe = Join-Path $pyExeDir "pythonw.exe"
    if (-not (Test-Path $pywExe)) { $pywExe = Join-Path $pyExeDir "python.exe" }
    $targetLnk = $pywExe
    $argsLnk = "`"$pywInstalado`""
}

$desktopLnk = Join-Path ([Environment]::GetFolderPath("Desktop")) "Auto-farm Patapon 3 DXD.lnk"
$startMenuDir = Join-Path ([Environment]::GetFolderPath("StartMenu")) "Programs\Auto-farm Patapon 3 DXD"
New-Item -ItemType Directory -Path $startMenuDir -Force | Out-Null
$startMenuLnk = Join-Path $startMenuDir "Auto-farm Patapon 3 DXD.lnk"

try {
    New-ShortcutLnk -lnkPath $desktopLnk -targetPath $targetLnk -arguments $argsLnk -workDir $InstallDir -iconPath $icoInstalado -desc "Auto-farm Patapon 3 DXD v$AppVersion"
    New-ShortcutLnk -lnkPath $startMenuLnk -targetPath $targetLnk -arguments $argsLnk -workDir $InstallDir -iconPath $icoInstalado -desc "Auto-farm Patapon 3 DXD v$AppVersion"
    Write-Ok "Accesos directos creados en Escritorio y Menú Inicio."
} catch {
    Write-Aviso "No se pudieron crear accesos directos: $($_.Exception.Message)"
}

Write-Host ""
Write-Host "¡Instalación completada! La app buscará e instalará nuevas versiones automáticamente." -ForegroundColor Green

if ($Launch) {
    if ($argsLnk) {
        Start-Process -FilePath $targetLnk -ArgumentList $argsLnk -WorkingDirectory $InstallDir
    } else {
        Start-Process -FilePath $targetLnk -WorkingDirectory $InstallDir
    }
}
