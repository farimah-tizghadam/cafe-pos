param(
    [switch]$IncludeLegacyCandidate,
    [string]$Python = 'python',
    [string]$InnoCompiler = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
)

$ErrorActionPreference = 'Stop'
function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Build command failed with exit code ${LASTEXITCODE}: $Program"
    }
}

Push-Location (Join-Path $PSScriptRoot '../..')
try {
    if (!(Test-Path $InnoCompiler -PathType Leaf)) {
        throw 'Install Inno Setup 6 or supply the full ISCC.exe path with -InnoCompiler.'
    }
    Invoke-Checked $Python @('-c', 'import struct, sys; assert sys.platform == "win32" and sys.version_info[:2] == (3, 13) and struct.calcsize("P") == 8, "Use 64-bit Windows Python 3.13"')
    $venv = Join-Path (Get-Location) 'build/windows-venv'
    Invoke-Checked $Python @('-m', 'venv', '--clear', $venv)
    $buildPython = Join-Path $venv 'Scripts\python.exe'
    Invoke-Checked $buildPython @('-m', 'pip', 'install', '-r', 'packaging/windows/requirements-build.txt')
    Invoke-Checked $buildPython @('-m', 'pip', 'check')

    $common = @('-m', 'PyInstaller', '--noconfirm', '--clean', '--windowed', '--icon', 'CafePOS.ico')
    Invoke-Checked $buildPython ($common + @(
        '--onedir', '--name', 'CafePOS', '--collect-data', 'customtkinter',
        '--hidden-import', 'keyring.backends.Windows', '--add-data', 'assets/fonts;assets/fonts',
        '--add-data', 'assets/website;assets/website',
        'gui.py'
    ))
    Invoke-Checked $buildPython ($common + @('--onefile', '--name', 'CafePOSRestore', '--collect-data', 'customtkinter',
        '--add-data', 'assets/fonts;assets/fonts', 'restore_worker.py'))
    Invoke-Checked $buildPython @('packaging/windows/collect-notices.py', 'dist/CafePOS/licenses')
    Invoke-Checked $InnoCompiler @('packaging\windows\CafePOS.iss')
    if ($IncludeLegacyCandidate) {
        Invoke-Checked $InnoCompiler @('/DTargetMinWindows=6.3', '/DSetupName=CafePOS-1.1.3-Windows81-x64-Candidate-Setup',
                                      'packaging\windows\CafePOS.iss')
    }
    $names = @('CafePOS-1.1.3-Setup.exe')
    if ($IncludeLegacyCandidate) {
        $names += 'CafePOS-1.1.3-Windows81-x64-Candidate-Setup.exe'
    }
    $sums = foreach ($name in $names) {
        $installer = Get-Item (Join-Path 'dist\installer' $name)
        $hash = (Get-FileHash $installer.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        Write-Host "Built $($installer.FullName)"
        Write-Host "SHA-256 $hash"
        "$hash  $name"
    }
    $sums | Set-Content -Encoding ascii 'dist\installer\SHA256SUMS.txt'
} finally {
    Pop-Location
}
