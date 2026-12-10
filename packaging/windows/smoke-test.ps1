# Run only on a disposable Windows build runner.
param([string]$InstallerName = 'CafePOS-1.1.3-Setup.exe',
      [string]$NetworkReport = '')
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$installer = Join-Path $repo (Join-Path 'dist\installer' $InstallerName)
$python = Join-Path $repo 'build\windows-venv\Scripts\python.exe'
$temp = Join-Path $env:RUNNER_TEMP ("CafePOS smoke " + [guid]::NewGuid().ToString('N'))
$program = Join-Path $temp 'Program'
$previousLocalAppData = $env:LOCALAPPDATA
$env:LOCALAPPDATA = Join-Path $temp 'Local data'
$data = Join-Path $env:LOCALAPPDATA 'CafePOS'
$database = Join-Path $data 'cafe.db'
$pos = $null
$worker = $null

function Install-CafePOS([string]$setup = $installer) {
    $result = Start-Process $setup -Wait -PassThru -ArgumentList @(
        '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/TASKS=desktopicon', "/DIR=`"$program`""
    )
    if ($result.ExitCode -ne 0) {
        throw "Installer exit code $($result.ExitCode)"
    }
}

function Test-Database([string]$stage) {
    & $python (Join-Path $PSScriptRoot 'smoke-data.py') $database $stage
    if ($LASTEXITCODE -ne 0) {
        throw "Database verification failed at $stage"
    }
}

function Open-CafePOS {
    $script:pos = Start-Process (Join-Path $program 'CafePOS.exe') -WorkingDirectory $program -PassThru
    $deadline = (Get-Date).AddSeconds(40)
    do {
        Start-Sleep -Milliseconds 250
        $pos.Refresh()
        if ($pos.HasExited) { throw 'CafePOS exited on startup.' }
    } while ($pos.MainWindowHandle -eq 0 -and (Get-Date) -lt $deadline)
    if ($pos.MainWindowHandle -eq 0) { throw 'The installed CafePOS main window did not appear.' }
    if ($pos.MainWindowTitle -notlike 'CafePOS |*') { throw "Unexpected window: $($pos.MainWindowTitle)" }
    if (!$pos.CloseMainWindow() -or !$pos.WaitForExit(10000) -or $pos.ExitCode -ne 0) {
        throw 'The installed app did not close normally.'
    }
}

try {
    Install-CafePOS
    foreach ($name in @('CafePOS.exe', 'CafePOSRestore.exe', 'VERSION.txt',
                         '_internal\assets\fonts\Vazirmatn-Regular.ttf',
                         '_internal\assets\fonts\Vazirmatn-Bold.ttf', '_internal\assets\fonts\OFL.txt',
                         '_internal\assets\website\default-content.json',
                         '_internal\assets\website\logo.webp')) {
        if (!(Test-Path (Join-Path $program $name))) { throw "Missing packaged file $name" }
    }
    $shortcuts = @(
        (Join-Path ([Environment]::GetFolderPath('Programs')) 'CafePOS\CafePOS.lnk'),
        (Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'CafePOS.lnk')
    )
    foreach ($shortcut in $shortcuts) {
        if (!(Test-Path $shortcut)) { throw "Shortcut missing at $shortcut" }
    }
    if (Get-ChildItem $program -Recurse -File | Where-Object { $_.Extension -eq '.db' -or $_.Name -eq 'menu-production.json' }) {
        throw 'Installer contains a database or publishing configuration.'
    }
    if (Test-Path $database) { throw 'Database exists before first launch.' }

    Open-CafePOS
    if (Test-Path (Join-Path $data 'menu-production.json')) { throw 'Publishing configuration should be absent.' }

    if ($NetworkReport) {
        $reportFile = Join-Path $temp 'network.json'
        $check = Start-Process (Join-Path $program 'CafePOS.exe') -Wait -PassThru -ArgumentList @(
            '--compatibility-check', "`"$reportFile`""
        )
        Get-Content $reportFile
        if ($check.ExitCode -ne 0) { throw 'Packaged TLS/API probe failed.' }
        Copy-Item $reportFile $NetworkReport
    }
    Test-Database 'fresh'
    $backup = Join-Path $data 'test backup.db'
    $worker = Start-Process (Join-Path $program 'CafePOSRestore.exe') -PassThru -ArgumentList @(
        "`"$backup`"", "`"$database`"", '0'
    )
    $log = Join-Path $data 'restore_log.txt'
    $deadline = (Get-Date).AddSeconds(40)
    do {
        Start-Sleep -Milliseconds 250
        if (Test-Path $log) {
            $restoreLog = Get-Content $log -Raw
            if ($restoreLog -match 'FAILED:') { throw $restoreLog }
            if ($restoreLog -match 'SUCCESS:') { break }
        }
    } while ((Get-Date) -lt $deadline)
    if ($restoreLog -notmatch 'SUCCESS:') { throw 'The packaged restore tool did not complete.' }
    # Close the informational dialog and its one-file launcher on the disposable runner.
    Get-Process CafePOSRestore -ErrorAction SilentlyContinue | Stop-Process -Force
    $worker.WaitForExit()
    Test-Database 'retained'

    $restoredDatabase = $database
    $env:LOCALAPPDATA = Join-Path $temp 'Legacy local data'
    $database = Join-Path $env:LOCALAPPDATA 'CafePOS\cafe.db'
    $previousSetup = Join-Path $temp 'CafePOS-1.1.1-Setup.exe'
    Invoke-WebRequest -Uri 'https://github.com/farimah-tizghadam/cafe-pos/releases/download/v1.1.1-content.1/CafePOS-1.1.1-Setup.exe' -OutFile $previousSetup
    $previousHash = (Get-FileHash $previousSetup -Algorithm SHA256).Hash
    if ($previousHash -ne '1d614045caff460124688faa612d955fdd654efe9321ab0d9f68d8d9dde3b715') {
        throw 'The previously released installer failed checksum verification.'
    }
    Install-CafePOS $previousSetup
    Open-CafePOS
    Test-Database 'legacy'
    Install-CafePOS
    Open-CafePOS
    if ((Get-Content (Join-Path $program 'VERSION.txt') -Raw).Trim() -ne 'CAFEPOS-WINDOWS-1.1.3') {
        throw 'Upgrade did not install the new version.'
    }
    Test-Database 'migrated'
    $uninstaller = Join-Path $program 'unins000.exe'
    $result = Start-Process $uninstaller -Wait -PassThru -ArgumentList @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART')
    if ($result.ExitCode -ne 0 -or (Test-Path (Join-Path $program 'CafePOS.exe'))) {
        throw "Uninstallation did not complete successfully ($($result.ExitCode))."
    }
    Test-Database 'migrated'
    $database = $restoredDatabase
    Test-Database 'retained'
    Write-Host 'Passed installation, shortcuts, first launch, restore, 1.1.1-to-1.1.3 upgrade and uninstall retention.'
} finally {
    if ($pos -and !$pos.HasExited) { Stop-Process -Id $pos.Id -Force }
    if ($worker -and !$worker.HasExited) {
        Get-Process CafePOSRestore -ErrorAction SilentlyContinue | Stop-Process -Force
    }
    $env:LOCALAPPDATA = $previousLocalAppData
    Remove-Item $temp -Recurse -Force -ErrorAction SilentlyContinue
}
