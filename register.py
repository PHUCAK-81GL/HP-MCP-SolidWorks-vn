"""Khai báo hoặc gỡ hp-solidworks trong cấu hình của Claude.

Ghi vào hai nơi: %USERPROFILE%\\.claude.json (Claude Code, tab Code) và
claude_desktop_config.json (tab Chat của Claude Desktop, nếu đã cài).
Chỉ sửa đúng mục 'hp-solidworks', các MCP khác giữ nguyên. Luôn sao lưu trước khi ghi.
"""
import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

NAME = "hp-solidworks"


def config_files(home, appdata, localappdata):
    files = [home / ".claude.json"]
    desktop = [appdata / "Claude", *sorted((localappdata / "Packages").glob("Claude_*/LocalCache/Roaming/Claude"))]
    files += [d / "claude_desktop_config.json" for d in desktop if d.is_dir()]
    return files


def update(path, entry):
    """entry=None nghĩa là gỡ. Trả về câu báo kết quả."""
    data = {}
    if path.exists():
        text = path.read_text(encoding="utf-8-sig")
        try:
            data = json.loads(text) if text.strip() else {}
        except json.JSONDecodeError as err:
            raise SystemExit(f"File cau hinh bi hong, KHONG sua: {path} ({err})")
    if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
        raise SystemExit(f"File cau hinh sai cau truc, KHONG sua: {path}")
    servers = data.get("mcpServers", {})
    if servers.get(NAME) == entry:
        return f"Khong can sua: {path}"
    if entry is None:
        del servers[NAME]
    else:
        servers[NAME] = entry
        data["mcpServers"] = servers
    if path.exists():
        shutil.copy2(path, f"{path}.bak-hpsolidworks-{time.strftime('%y%m%d-%H%M%S')}")
    tmp = path.with_name(path.name + ".hpsolidworks.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return f"{'Da go khoi' if entry is None else 'Da khai bao vao'}: {path}"


def main():
    sys.stdout.reconfigure(errors="replace")  # ten thu muc co dau khong lam hong lenh
    ap = argparse.ArgumentParser()
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--home", type=Path, default=Path.home())
    ap.add_argument("--appdata", type=Path, default=Path(os.environ["APPDATA"]))
    ap.add_argument("--localappdata", type=Path, default=Path(os.environ["LOCALAPPDATA"]))
    a = ap.parse_args()
    here = Path(__file__).resolve().parent
    entry = None if a.remove else {"type": "stdio", "command": sys.executable, "args": [str(here / "server.py")]}
    for path in config_files(a.home, a.appdata, a.localappdata):
        print(update(path, entry))


if __name__ == "__main__":
    main()
