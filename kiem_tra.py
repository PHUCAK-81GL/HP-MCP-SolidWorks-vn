"""Tu kiem tra HP-MCP-SolidWorks tren SOLIDWORKS THAT cua may nay (khong can Claude).

Cach dung: mo SOLIDWORKS, roi chay  python\\python.exe kiem_tra.py
Viec lam: tao file moi, dung mot khoi thu, do lai the tich, lap rap, xuat file vao thu muc tam, roi dong cac file thu.
Khong mo, khong sua, khong dong file nao dang co san cua nguoi dung. Ket qua ghi vao thu muc ket-qua.
Ngay viet: 30/12/2026.
"""
import math
import platform
import sys
import tempfile
import time
from pathlib import Path

import server

L, W, H = 100, 50, 20              # khoi thu, mm
HOLE = math.pi * 5**2 * H          # lo phi 10 xuyen
FILLET = (1 - math.pi / 4) * 5**2 * H   # bo R5 mot canh dung
CHAMFER = 2 * 2 / 2 * H            # vat 2 mm mot canh dung


class Skip(Exception):
    """Buoc nay can mot buoc truoc da hong."""


def near(got, want, tol=0.01):
    """Sai lech cho phep tinh theo phan tram."""
    if abs(got - want) > abs(want) * tol / 100:
        raise AssertionError(f"do duoc {got:.3f}, dung ra phai la {want:.3f}")


class Check:
    def __init__(self, folder):
        self.dir, self.done, self.rows = Path(folder), set(), []
        self.part, self.asm = self.dir / "thu.sldprt", self.dir / "lap.sldasm"

    def step(self, name, func, *needs):
        try:
            if set(needs) - self.done:
                raise Skip("bo qua vi buoc truoc chua dat: " + ", ".join(sorted(set(needs) - self.done)))
            text, state = func() or "", "DAT"
            self.done.add(func.__name__)
        except Skip as err:
            state, text = "BO QUA", str(err)
        except Exception as err:  # moi loi deu phai hien ra ket qua, khong dung giua chung
            state, text = "CHUA DAT", f"{type(err).__name__}: {err}"
        self.rows.append((state, name, text))
        print(f"  {state}: {name}" + (f" ({text})" if text else ""), flush=True)

    # ---------- Cac buoc ----------
    def ket_noi(self):
        info = server.sw_ping()
        self.version = info["solidworks"]
        return f"SOLIDWORKS {self.version}, dang mo {len(info['documents'])} file"

    def tao_part(self):
        server.sw_new_document("part")

    def dun(self):
        self.volume = L * W * H
        sketch = server.sw_sketch("front", [{"type": "rectangle", "x1": 0, "y1": 0, "x2": L, "y2": W}])["sketch"]
        out = server.sw_extrude(sketch, H)
        self.boss = out["feature"]
        near(out["volume_mm3"], self.volume)
        size = sorted(b - a for a, b in zip(out["box_mm"]["min"], out["box_mm"]["max"]))
        for got, want in zip(size, sorted((L, W, H))):
            near(got, want, 0.5)

    def cat(self):
        sketch = server.sw_sketch("front", [{"type": "circle", "x": L / 2, "y": W / 2, "d": 10}])["sketch"]
        out = server.sw_cut(sketch)
        near(out["volume_mm3"], self.volume - HOLE)
        self.volume -= HOLE

    def edge(self, x, y):
        for e in server.sw_list_edges():
            if e["kind"] == "line" and all(abs(p[0] - x) < 0.01 and abs(p[1] - y) < 0.01 for p in (e["start"], e["end"])):
                return e["pick"]
        raise AssertionError(f"khong thay canh dung tai x={x}, y={y}")

    def canh(self):
        edges = server.sw_list_edges()
        self.edge(0, 0)
        circles = [e for e in edges if e["kind"] == "circle"]
        if len(circles) != 2 or any(abs(e["radius"] - 5) > 0.001 for e in circles):
            raise AssertionError(f"phai co 2 canh tron ban kinh 5, doc duoc {len(circles)}")
        return f"{len(edges)} canh"

    def bo(self):
        out = server.sw_fillet([self.edge(0, 0)], 5)
        near(out["volume_mm3"], self.volume - FILLET)
        self.volume -= FILLET

    def vat(self):
        out = server.sw_chamfer([self.edge(L, W)], 2)
        near(out["volume_mm3"], self.volume - CHAMFER)
        self.volume -= CHAMFER

    def kich_thuoc(self):
        dims = [d for d in server.sw_list_dimensions() if d["name"].endswith("@" + self.boss) and abs(d["value"] - H) < 0.001]
        if not dims:
            raise AssertionError("khong thay kich thuoc chieu cao khoi")
        out = server.sw_set_dimension(dims[0]["name"], 30)
        self.volume *= 30 / H
        near(out["volume_mm3"], self.volume)
        return f"{dims[0]['name']} tu 20 thanh 30"

    def vat_lieu(self):
        out = server.sw_set_material("Plain Carbon Steel")
        near(out["mass_kg"], out["volume_mm3"] * 1e-9 * out["density_kg_m3"], 0.1)
        return f"{out['mass_kg']} kg, khoi luong rieng {out['density_kg_m3']} kg/m3"

    def thuoc_tinh(self):
        server.sw_set_property("Description", "Khối thử HP")
        if server.sw_get_properties().get("Description") != "Khối thử HP":
            raise AssertionError("doc lai khong dung chu da ghi")

    def luu(self):
        server.sw_save_new(str(self.part))
        try:
            server.sw_save_new(str(self.part))
        except server.SwError:
            return "luu lan hai cung ten bi tu choi dung nhu thiet ke"
        raise AssertionError("lan luu thu hai KHONG bi chan")

    def xuat(self):
        for ext in ("step", "stl"):
            server.sw_export(str(self.dir / f"thu.{ext}"))
        return "STEP, STL"

    def chup_anh(self):
        if not server.sw_screenshot().data.startswith(b"\x89PNG"):
            raise AssertionError("anh khong dung dinh dang PNG")

    def lap_rap(self):
        server.sw_new_document("assembly")
        self.a = server.sw_add_component(str(self.part))["component"]
        self.b = server.sw_add_component(str(self.part), 300, 0, 0)["component"]
        rows = server.sw_bom()["rows"]
        if len(rows) != 1 or rows[0]["quantity"] != 2:
            raise AssertionError(f"dem vat tu sai: {rows}")

    def ghep(self):
        server.sw_mate_planes(self.b, "front", self.a, "front")
        out = server.sw_mate_planes(self.b, "right", self.a, "right", "distance", 150)
        pos = {c["name"]: c["origin_mm"] for c in out["components"]}
        near(abs(pos[self.b][0] - pos[self.a][0]), 150)
        near(1 + abs(pos[self.b][2] - pos[self.a][2]), 1)

    def ban_ve(self):
        server.sw_new_document("drawing", "A3")
        n = len(server.sw_add_standard_views(str(self.part))["views"])
        if n < 3:
            raise AssertionError(f"chi co {n} hinh chieu")
        server.sw_drawing_scale(1, 2)
        server.sw_export(str(self.dir / "thu.pdf"))

    def run(self):
        self.step("Ket noi SOLIDWORKS", self.ket_noi)
        self.step("Tao part moi", self.tao_part, "ket_noi")
        self.step("Dun khoi 100x50x20", self.dun, "tao_part")
        self.step("Cat lo phi 10 xuyen", self.cat, "dun")
        self.step("Doc danh sach canh", self.canh, "cat")
        self.step("Bo canh R5", self.bo, "canh")
        self.step("Vat canh 2 mm", self.vat, "canh")
        self.step("Doi chieu cao 20 thanh 30", self.kich_thuoc, "dun")
        self.step("Gan vat lieu, tinh khoi luong", self.vat_lieu, "dun")
        self.step("Ghi thuoc tinh co dau tieng Viet", self.thuoc_tinh, "tao_part")
        self.step("Luu file, khong ghi de", self.luu, "dun")
        self.step("Xuat STEP va STL", self.xuat, "dun")
        self.step("Chup anh khung nhin", self.chup_anh, "tao_part")
        self.step("Lap rap 2 chi tiet, dem vat tu", self.lap_rap, "luu")
        self.step("Ghep mat phang, cach 150 mm", self.ghep, "lap_rap")
        self.step("Ban ve 3 hinh chieu, xuat PDF", self.ban_ve, "luu")


def titles():
    return [d["title"] for d in server.sw_ping()["documents"]]


def close_new(before):
    """Chi dong cac file mo ra trong luc thu. Ban ve, lap rap dong truoc vi con giu chi tiet."""
    app = server.connect()
    order = {"drawing": 0, "assembly": 1}
    for d in sorted(server.sw_ping()["documents"], key=lambda d: order.get(d["kind"], 2)):
        if d["title"] not in before:
            app.call("CloseDoc", d["title"])
    return [t for t in titles() if t not in before]


def main():
    sys.stdout.reconfigure(errors="replace")
    print("=== TU KIEM TRA HP-MCP-SolidWorks ===\nDung bam vao SOLIDWORKS trong luc chay.")
    try:
        before = titles()
    except server.SwError as err:
        print("CHUA CHAY DUOC:", err)
        return 1
    with tempfile.TemporaryDirectory(prefix="hp-sw-", ignore_cleanup_errors=True) as folder:
        c = Check(folder)
        try:
            c.run()
        finally:
            try:
                left = close_new(before)
            except server.SwError as err:
                left = [str(err)]
    if left:
        print("  LUU Y: con file thu chua dong, hay tu dong va KHONG luu:", ", ".join(left))
    bad = [r for r in c.rows if r[0] != "DAT"]
    summary = f"{len(c.rows) - len(bad)}/{len(c.rows)} buoc dat"
    out = Path(__file__).resolve().parent / "ket-qua" / f"kiem-tra-{time.strftime('%y%m%d-%H%M%S')}.txt"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join([f"HP-MCP-SolidWorks {server.__version__}", f"SOLIDWORKS {getattr(c, 'version', '?')}",
                              f"Windows {platform.version()}", summary, ""] + [" | ".join(r) for r in c.rows]) + "\n", encoding="utf-8-sig")
    print(f"\nKET QUA: {summary}." + ("" if bad else " Dung duoc tren may nay."))
    if bad:
        print("Cac buoc chua dat: KHONG giao cho khach dung nhung viec do. Gui file ket qua cho nguoi viet de sua.")
    print("File ket qua:", out)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
