"""Cai HP-MCP-SolidWorks cho may khach. Khong can cai Python, khong can mang, khong can quyen quan tri.

Cach dung (mo cua so lenh trong thu muc nay):
  python\\python.exe cai.py               cai
  python\\python.exe cai.py --kiem-tra    chi xem may du dieu kien chua, khong cai gi
  python\\python.exe cai.py --go          go khai bao khoi Claude, khong xoa file
Viec lam: chep thu muc nay vao C:\\HP-MCP-SolidWorks (file cu khac noi dung duoc cat rieng), roi khai bao voi Claude.
Ngay viet: 30/12/2026.
"""
import argparse
import filecmp
import os
import shutil
import subprocess
import sys
import time
import winreg
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKIP = {"__pycache__", ".venv", ".git", "ket-qua", "ban-cu"}


def note(kind, text):
    print(f"  {kind}: {text}")


def solidworks_version():
    """Nam phien ban SOLIDWORKS da dang ky trong Windows, None neu chua cai."""
    try:
        cur = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, r"SldWorks.Application\CurVer")
        return 1992 + int(cur.rsplit(".", 1)[1])
    except (OSError, ValueError, IndexError):
        try:
            winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"SldWorks.Application").Close()
            return "khong ro nam"
        except OSError:
            return None


def running(name):
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {name}", "/NH"], capture_output=True, text=True, errors="replace").stdout
    return name.lower() in out.lower()


def check(appdata, localappdata):
    """In tinh trang may. Tra ve True neu cai duoc."""
    ok = sys.maxsize > 2**32
    note("DAT" if ok else "CHUA DAT", "Windows 64 bit")
    year = solidworks_version()
    note("DAT" if year else "LUU Y", f"SOLIDWORKS {year}" if year else "chua thay SOLIDWORKS tren may nay, cai SOLIDWORKS truoc khi dung")
    desktop = (appdata / "Claude").is_dir() or any((localappdata / "Packages").glob("Claude_*"))
    note("DAT" if desktop else "LUU Y", "Claude Desktop" if desktop else
         "chua thay Claude Desktop. Cai Claude, dang nhap, mo mot lan, tat han, roi chay lai cai.py")
    if running("claude.exe"):
        note("LUU Y", "Claude dang mo. Nen tat han Claude (chuot phai bieu tuong o goc phai man hinh, chon Quit) truoc khi cai")
    return ok


def copy_all(dest):
    """Chep bo cai vao dest. File cu khac noi dung thi cat vao ban-cu, khong mat gi."""
    old = dest / "ban-cu" / time.strftime("%y%m%d-%H%M%S")
    copied = saved = 0
    for src in HERE.rglob("*"):
        rel = src.relative_to(HERE)
        if src.is_dir() or SKIP & set(rel.parts):
            continue
        dst = dest / rel
        if dst.exists():
            if filecmp.cmp(src, dst, shallow=False):
                continue
            (old / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, old / rel)
            saved += 1
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied += 1
    note("DAT", f"da chep {copied} file vao {dest}" + (f", {saved} file cu cat trong {old}" if saved else ""))


def run(py, *args):
    """Chay python di kem bo cai. Ban nay bo qua bien moi truong PYTHON..., nen phai dat ma chu bang tham so."""
    r = subprocess.run([str(a) for a in (py, "-X", "utf8", *args)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout + r.stderr).strip()


def main():
    sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", type=Path, default=Path("C:/HP-MCP-SolidWorks"))
    ap.add_argument("--kiem-tra", action="store_true")
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--test-home", type=Path, help="chi de chay thu, khong dung cau hinh that")
    a = ap.parse_args()
    dest, home = a.dest.resolve(), a.test_home
    reg = ["--home", home, "--appdata", home / "Roaming", "--localappdata", home / "Local"] if home else []
    appdata, local = (home / "Roaming", home / "Local") if home else (Path(os.environ["APPDATA"]), Path(os.environ["LOCALAPPDATA"]))
    py = dest / "python" / "python.exe"

    print("=== HP-MCP-SolidWorks ===")
    if a.go:
        if not py.is_file():
            note("CHUA DAT", f"khong thay ban cai o {dest}")
            return 1
        code, out = run(py, dest / "register.py", "--remove", *reg)
        print(out)
        print("CHUA GO DUOC" if code else f"DA GO khoi Claude. Thu muc {dest} van con, muon thi tu xoa.")
        return code
    if not (HERE / "python" / "python.exe").is_file():
        note("CHUA DAT", "thieu thu muc python. Hay GIAI NEN het file ZIP bo cai (tai o muc Releases) roi chay lai")
        return 1
    print("[1/4] Xem may")
    if not check(appdata, local):
        return 1
    if a.kiem_tra:
        print("MAY CAI DUOC. Xem cac dong LUU Y o tren neu co.")
        return 0
    print("[2/4] Chep chuong trinh")
    try:
        if dest != HERE:
            dest.mkdir(parents=True, exist_ok=True)
            copy_all(dest)
    except PermissionError as err:
        note("CHUA DAT", f"khong ghi duoc {err.filename}. Tat han Claude roi chay lai. Neu phan mem bao ve chan thi dung lai, doc thong bao cua no")
        return 1
    print("[3/4] Chay thu chuong trinh")
    code, out = run(py, "-c", "import server; print(server.__version__)")
    if code:
        note("CHUA DAT", f"chuong trinh khong khoi dong duoc: {out[-500:]}")
        return 1
    note("DAT", f"ban {out}")
    print("[4/4] Khai bao voi Claude")
    code, out = run(py, dest / "register.py", *reg)
    print("  " + out.replace("\n", "\n  "))
    if code:
        note("CHUA DAT", "chua khai bao duoc voi Claude")
        return 1
    print("\nCAI XONG. Viec tiep theo:")
    print("  1. Mo SOLIDWORKS, chay:  " + f'"{py}" "{dest / "kiem_tra.py"}"' + "  de thu tren SOLIDWORKS cua may nay.")
    print("  2. Tat han Claude, mo lai, go: kiem tra ket noi SOLIDWORKS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
