# Find a working Python (or fetch a private portable copy), then run check.py.
# Keep this file ASCII-only: Windows PowerShell 5.1 may misread other characters.
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false } catch {}
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHON_MANAGER_AUTOMATIC_INSTALL = 'false'

function Test-Python($exe, $pre) {
    # Really run it: "python" may be the Microsoft Store placeholder.
    try { $out = & $exe @pre -c 'import sys;print(sys.version_info[0]*100+sys.version_info[1])' 2>$null } catch { return $false }
    $num = 0
    return ([int]::TryParse("$out".Trim(), [ref]$num) -and $num -ge 308 -and $num -lt 400)
}

$home2 = [Environment]::GetFolderPath('UserProfile')
$base = Join-Path $home2 'codex-jiangzhi'
$portable = Join-Path (Join-Path $base 'python') 'python.exe'
$list = @(@($portable), @('py', '-3'), @('python'), @('python3'))
if ($env:LOCALAPPDATA) {
    Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python3*\python.exe') -ErrorAction SilentlyContinue |
        ForEach-Object { $list += , @($_.FullName) }
}
$exe = $null; $pre = @()
foreach ($item in $list) {
    $cmd = Get-Command $item[0] -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $cmd) { continue }
    $rest = @($item | Select-Object -Skip 1)
    if (Test-Python $cmd.Path $rest) { $exe = $cmd.Path; $pre = $rest; break }
}

if (-not $exe) {
    $arch = 'amd64'; $sha = '4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3'
    if ("$env:PROCESSOR_ARCHITECTURE $env:PROCESSOR_ARCHITEW6432" -match 'ARM64') {
        $arch = 'arm64'; $sha = '3065efc3d382d1cda66757ac71ade11904fa6e350f5a97eb74811acd71ba5532'
    }
    try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 3072 } catch {}
    New-Item -ItemType Directory -Force $base | Out-Null
    $zip = Join-Path $base 'python.zip'
    foreach ($site in 'https://registry.npmmirror.com/-/binary/python', 'https://www.python.org/ftp/python') {
        try {
            Invoke-WebRequest "$site/3.12.10/python-3.12.10-embed-$arch.zip" -OutFile $zip -UseBasicParsing -TimeoutSec 120 -ErrorAction Stop
            if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $sha) { continue }
            Expand-Archive $zip (Join-Path $base 'python') -Force -ErrorAction Stop
            if (Test-Python $portable @()) { $exe = $portable; break }
        } catch {}
    }
    Remove-Item $zip -ErrorAction SilentlyContinue
    if (-not $exe) { Write-Output 'FAILED: no usable Python, and the portable copy could not be downloaded. Check the network and retry.'; exit 1 }
}

# Prefer the Codex that is running us: an older copy on PATH may not know the current model.
try {
    $id = $PID
    for ($i = 0; $i -lt 15 -and $id; $i++) {
        $p = Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction Stop
        if ($p.Name -eq 'codex.exe' -and $p.ExecutablePath) { $env:JIANGZHI_CODEX = $p.ExecutablePath; break }
        $id = $p.ParentProcessId
    }
} catch {}

& $exe @pre (Join-Path $PSScriptRoot 'check.py') @args
exit $LASTEXITCODE
