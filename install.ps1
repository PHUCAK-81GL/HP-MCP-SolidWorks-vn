# Cai HP-MCP-SolidWorks. Tham so: -Dest <thu muc cai>  -Uninstall  -TestHome <thu muc> (chi de chay thu, khong dung cau hinh that)
param([string]$Dest = "C:\HP-MCP-SolidWorks", [string]$TestHome = "", [switch]$Uninstall)
$ErrorActionPreference = "Stop"
$files = "server.py", "sw_com.py", "kiem_tra.py", "register.py", "requirements.txt", "README.md", "LICENSE"
$py = Join-Path $Dest ".venv\Scripts\python.exe"
$reg = @((Join-Path $Dest "register.py"))
if ($TestHome) { $reg += "--home", $TestHome, "--appdata", "$TestHome\Roaming", "--localappdata", "$TestHome\Local" }

function Find-Python {
    foreach ($c in @(@("py", "-3"), @("python"))) {
        if (-not (Get-Command $c[0] -ErrorAction SilentlyContinue)) { continue }
        $extra = @($c | Select-Object -Skip 1)
        try { $v = & $c[0] @extra -c "import sys; print(int(sys.version_info >= (3, 10)))" } catch { continue }
        if ($LASTEXITCODE -eq 0 -and "$v".Trim() -eq "1") { return ,$c }
    }
    return $null
}

try {
    if ($Uninstall) {
        if (-not (Test-Path $py)) { throw "Khong thay ban cai o $Dest" }
        & $py @reg --remove
        if ($LASTEXITCODE -ne 0) { throw "Go khai bao bi loi" }
        Write-Host "`nDA GO hp-solidworks khoi Claude. Thu muc $Dest van con, muon thi tu xoa." -ForegroundColor Green
        exit 0
    }
    foreach ($f in $files) {
        if (-not (Test-Path (Join-Path $PSScriptRoot $f))) { throw "Thieu file $f. Hay GIAI NEN het file ZIP roi moi bam CaiDat.bat." }
    }
    Write-Host "[1/4] Tim Python..."
    $cmd = Find-Python
    if (-not $cmd) { throw "Chua co Python 3.10 tro len. Tai o https://www.python.org/downloads/ , khi cai nho tick 'Add python.exe to PATH', roi chay lai." }

    Write-Host "[2/4] Chep chuong trinh vao $Dest ..."
    New-Item -ItemType Directory -Force $Dest | Out-Null
    if ((Resolve-Path $Dest).Path.TrimEnd('\') -ne $PSScriptRoot.TrimEnd('\')) {
        foreach ($f in $files) { Copy-Item (Join-Path $PSScriptRoot $f) $Dest -Force }
    }

    Write-Host "[3/4] Cai thu vien (can mang, khoang 1-2 phut)..."
    if (-not (Test-Path $py)) {
        $extra = @($cmd | Select-Object -Skip 1)
        & $cmd[0] @extra -m venv (Join-Path $Dest ".venv")
        if ($LASTEXITCODE -ne 0) { throw "Tao moi truong Python bi loi" }
    }
    & $py -m pip install --quiet --disable-pip-version-check -r (Join-Path $Dest "requirements.txt")
    if ($LASTEXITCODE -ne 0) { throw "Cai thu vien bi loi. Kiem tra mang roi chay lai." }
    & $py -c "import sys; sys.path.insert(0, sys.argv[1]); import server" $Dest
    if ($LASTEXITCODE -ne 0) { throw "Chuong trinh khong khoi dong duoc" }

    Write-Host "[4/4] Khai bao voi Claude..."
    & $py @reg
    if ($LASTEXITCODE -ne 0) { throw "Khai bao voi Claude bi loi" }

    Write-Host "`nCAI XONG. Tat han Claude roi mo lai, mo SOLIDWORKS, va noi: kiem tra ket noi SOLIDWORKS" -ForegroundColor Green
} catch {
    Write-Host "`nLOI: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
