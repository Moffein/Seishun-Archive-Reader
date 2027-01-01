$ErrorActionPreference = 'Stop'
# An unfinished download cannot start, and older versions lack an option that setup needs.
function Test-Uv($path) {
    try { return [bool]((& $path pip install --help | Out-String) -match '--excludes') }
    catch { return $false }
}
try {
    $root = Split-Path -Parent $PSScriptRoot
    Set-Location -LiteralPath $root
    $env:UV_INSTALL_DIR = Join-Path $root '.tools\uv'
    $env:UV_NO_MODIFY_PATH = '1'
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $root '.tools\python'
    $env:UV_CACHE_DIR = Join-Path $root '.tools\cache\uv'
    $env:UV_PYTHON_PREFERENCE = 'only-managed'
    $env:PYTHONUTF8 = '1'
    $uv = Join-Path $env:UV_INSTALL_DIR 'uv.exe'
    if (-not ((Test-Path -LiteralPath $uv) -and (Test-Uv $uv))) {
        $existing = Get-Command uv -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($existing -and (Test-Uv $existing.Source)) { $uv = $existing.Source }
        else {
            if (Test-Path -LiteralPath $uv) { Remove-Item -LiteralPath $uv -Force }
            New-Item -ItemType Directory -Force -Path (Join-Path $root '.tools') | Out-Null
            $installer = Join-Path $root '.tools\uv-install.ps1'
            [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
            Invoke-WebRequest -UseBasicParsing -Uri 'https://astral.sh/uv/install.ps1' -OutFile $installer
            & powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File $installer
            if ($LASTEXITCODE -ne 0) { throw 'uv installation failed.' }
            if (-not (Test-Path -LiteralPath $uv)) { throw 'uv installation did not produce uv.exe.' }
        }
    }
    $env:BA_SETUP_UV = $uv
    # "uv run" would start setup from .venv, which setup may have to rebuild.
    & $uv python install --no-bin --no-registry 3.11
    if ($LASTEXITCODE -ne 0) { throw 'Python could not be installed.' }
    $python = & $uv python find --no-project --system 3.11
    if ($LASTEXITCODE -ne 0) { throw 'The installed Python was not found.' }
    & $python (Join-Path $root 'setup\install.py') @args
    exit $LASTEXITCODE
}
catch {
    Write-Error $_
    exit 1
}
