"""Dong bo cai tron goi (kem Python) cho may khach.

Chay:  python dong-goi/dong_goi.py <python-3.12.x-embed-amd64.zip> <thu muc ra>
Can Python 3.12 64 bit tren may dong goi va co mang de tai thu vien.
"""
import hashlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ["cai.py", "kiem_tra.py", "server.py", "sw_com.py", "register.py", "README.md", "LICENSE"]
EMBED_SHA256 = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"  # python.org, 3.12.10
JUNK = ["pythonwin", "adodbapi", "isapi", "bin", "PyWin32.chm", "win32/Demos", "win32/test", "win32com/demos", "win32com/test"]


def main(embed, out):
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("Can chay bang Python 3.12 de tai dung thu vien")
    if hashlib.sha256(Path(embed).read_bytes()).hexdigest() != EMBED_SHA256:
        raise SystemExit("File Python tai ve khong dung ma SHA256")
    version = next(line.split('"')[1] for line in (ROOT / "server.py").read_text(encoding="utf-8").splitlines() if line.startswith("__version__"))
    name = f"HP-MCP-SolidWorks-BoCai-{version}"
    kit = Path(out).resolve() / name
    if kit.exists():
        raise SystemExit(f"Da co {kit}, hay chon thu muc ra khac")
    py = kit / "python"
    with zipfile.ZipFile(embed) as z:
        z.extractall(py)
    # Thu muc cha chua server.py; "import site" de pywin32 nap duoc cac file .pth
    (py / "python312._pth").write_text("python312.zip\n.\nLib\\site-packages\n..\nimport site\n", encoding="ascii")
    site = py / "Lib" / "site-packages"
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "--no-compile", "--only-binary", ":all:",
                    "--target", site, "-r", ROOT / "requirements.txt"], check=True)
    for j in JUNK:
        p = site / j
        shutil.rmtree(p) if p.is_dir() else p.unlink(missing_ok=True)
    for f in APP:
        shutil.copy2(ROOT / f, kit / f)
    guide = (ROOT / "dong-goi" / "HUONG-DAN-CAI.txt").read_text(encoding="utf-8")
    (kit / "HUONG-DAN-CAI.txt").write_text(guide, encoding="utf-8-sig", newline="\r\n")
    libs = sorted(p.name.removesuffix(".dist-info").replace("-", " ", 1) for p in site.glob("*.dist-info"))
    (kit / "PHAN-MEM-KEM-THEO.txt").write_text(
        "Python 3.12.10 (python.org). Giay phep: python\\LICENSE.txt\nThu vien Python, giay phep nam trong tung thu muc .dist-info cua "
        "python\\Lib\\site-packages:\n" + "\n".join(libs) + "\n", encoding="utf-8", newline="\r\n")
    target = kit.parent / f"{name}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(kit.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                z.write(f, f.relative_to(kit.parent))
    print(target, target.stat().st_size, hashlib.sha256(target.read_bytes()).hexdigest())


if __name__ == "__main__":
    main(*sys.argv[1:])
