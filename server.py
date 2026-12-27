"""HP-MCP-SolidWorks: cầu nối MCP giữa Claude và SOLIDWORKS đang mở.

Đơn vị: mọi công cụ nhận và trả mm, độ, kg. Bên trong API SOLIDWORKS dùng mét và radian.
"""
import contextlib
import io
import math
import tempfile
from pathlib import Path

from mcp.server.fastmcp import FastMCP, Image

from sw_com import EMPTY, NOTHING, SwError, connect, out_bool, out_long, out_text

__version__ = "0.1.0"
mcp = FastMCP("hp-solidworks")

PART, ASSEMBLY, DRAWING = 1, 2, 3
KINDS = {"part": PART, "assembly": ASSEMBLY, "drawing": DRAWING}
KIND_NAMES = {v: k for k, v in KINDS.items()}
EXT = {PART: ".sldprt", ASSEMBLY: ".sldasm", DRAWING: ".slddrw"}
TEMPLATE_PREF = {PART: 8, ASSEMBLY: 9, DRAWING: 10}
PAPER = {"A4": 6, "A3": 8, "A2": 9, "A1": 10, "A0": 11}
PLANES = {"front": 0, "top": 1, "right": 2}  # thứ tự 3 mặt chuẩn trong cây thư mục, không phụ thuộc ngôn ngữ
BLIND, THROUGH_ALL, MID_PLANE = 0, 1, 6
MATES = {"coincident": 0, "parallel": 3, "distance": 5}
ALIGN = {"aligned": 0, "anti_aligned": 1, "closest": 2}
EXPORTS = {PART: (".step", ".stl", ".x_t", ".igs", ".pdf"), ASSEMBLY: (".step", ".stl", ".x_t", ".igs", ".pdf"),
           DRAWING: (".pdf", ".dwg", ".dxf")}
SILENT, COPY = 1, 2


# ---------- Hàm dùng chung ----------

def _m(mm):
    return float(mm) / 1000


def _mm(m):
    return round(m * 1000, 4)


def _choice(value, table, label):
    if value not in table:
        raise ValueError(f"{label} phải là một trong: {', '.join(table)}")
    return table[value]


def _positive(value, label):
    if not float(value) > 0:
        raise ValueError(f"{label} phải lớn hơn 0")
    return float(value)


def _doc(*kinds):
    app = connect()
    doc = app.get("ActiveDoc")
    if doc is None:
        raise SwError("SOLIDWORKS chưa mở file nào.")
    kind = doc.call("GetType")
    if kinds and kind not in kinds:
        raise SwError(f"Lệnh này cần file {' hoặc '.join(KIND_NAMES[k] for k in kinds)}, file đang hiện là {KIND_NAMES.get(kind, 'loại khác')}.")
    return app, doc, kind


def _features(owner):
    f = owner.call("FirstFeature")
    while f is not None:
        yield f
        f = f.call("GetNextFeature")


def _planes(owner):
    """Ba mặt chuẩn Front, Top, Right của chi tiết, cụm lắp hoặc một component."""
    out = []
    for f in _features(owner):
        if f.call("GetTypeName2") == "RefPlane":
            out.append(f)
            if len(out) == 3:
                return out
    raise SwError("Không thấy đủ 3 mặt chuẩn trong file.")


def _find_feature(doc, name):
    for f in _features(doc):
        if f.get("Name").lower() == name.lower():
            return f
    raise SwError(f"Không thấy '{name}' trong cây thư mục. Gọi sw_list_features để xem tên.")


def _mass(doc):
    """[tâm x,y,z, thể tích, diện tích, khối lượng, ...] theo m, kg; None nếu chưa có khối đặc."""
    status = out_long()
    v = doc.get("Extension").call("GetMassProperties2", 1, status, False)
    return v if status.value == 0 and v else None


def _volume(doc):
    v = _mass(doc)
    return v[3] * 1e9 if v else 0.0


def _state(doc):
    """Thể tích và hộp bao, để đối chiếu ngay sau mỗi lệnh dựng."""
    out = {"volume_mm3": round(_volume(doc), 3)}
    box = doc.call("GetPartBox", True)
    if box and any(box):
        out["box_mm"] = {"min": [_mm(v) for v in box[:3]], "max": [_mm(v) for v in box[3:]]}
    return out


def _built(doc, feature, before, grow, what):
    """Lệnh dựng chỉ tính là đạt khi có feature, không báo lỗi và thể tích đổi đúng chiều."""
    if feature is None:
        raise SwError(f"SOLIDWORKS không tạo được {what}. Kiểm tra biên dạng có kín không, kích thước có hợp lý không.")
    warn = out_bool()
    error = feature.call("GetErrorCode2", warn)
    after = _volume(doc)
    changed = after > before + 1e-6 if grow else after < before - 1e-6 if grow is False else abs(after - before) > 1e-6
    if (error and not warn.value) or not changed:
        name = feature.get("Name")
        doc.call("ClearSelection2", True)
        feature.call("Select2", False, 0)
        doc.get("Extension").call("DeleteSelection2", 2)
        raise SwError(f"{what} '{name}' không cho kết quả đúng (mã {error}, thể tích {before:.1f} thành {after:.1f} mm3), đã xóa.")
    return {"feature": feature.get("Name"), **_state(doc)}


def _path(path, exts):
    p = Path(path)
    if not p.is_absolute():
        raise ValueError("Cần đường dẫn đầy đủ, ví dụ D:\\Ban ve\\tru.sldprt")
    if p.suffix.lower() not in exts:
        raise ValueError(f"Đuôi file phải là {', '.join(exts)}")
    if p.exists():
        raise SwError(f"File đã có, không ghi đè: {p}")
    if not p.parent.is_dir():
        raise SwError(f"Chưa có thư mục: {p.parent}")
    return p


def _save(doc, path, options):
    errors, warnings = out_long(), out_long()
    ok = doc.get("Extension").call("SaveAs", str(path), 0, options, NOTHING, errors, warnings)
    if not ok or not path.is_file() or path.stat().st_size == 0:
        raise SwError(f"SOLIDWORKS không ghi được file {path} (mã lỗi {errors.value})")
    return {"path": str(path), "bytes": path.stat().st_size}


# ---------- Kết nối, file ----------

@mcp.tool()
def sw_ping() -> dict:
    """Kiểm tra kết nối: phiên bản SOLIDWORKS, các file đang mở, file đang hiện."""
    app = connect()
    active = app.get("ActiveDoc")
    return {"solidworks": app.call("RevisionNumber"), "mcp": __version__,
            "documents": [{"title": d.call("GetTitle"), "kind": KIND_NAMES.get(d.call("GetType"), "khác")} for d in app.call("GetDocuments") or ()],
            "active": active.call("GetTitle") if active else None}


@mcp.tool()
def sw_new_document(kind: str, paper: str = "A3") -> dict:
    """Tạo file mới từ template mặc định của SOLIDWORKS. kind: part, assembly, drawing (paper chỉ dùng cho drawing)."""
    code, size = _choice(kind, KINDS, "kind"), _choice(paper, PAPER, "paper")
    app = connect()
    template = app.call("GetUserPreferenceStringValue", TEMPLATE_PREF[code])
    if not template or not Path(template).is_file():
        raise SwError("SOLIDWORKS chưa đặt template mặc định. Vào Tools > Options > System Options > Default Templates để chọn.")
    doc = app.call("NewDocument", template, size if code == DRAWING else 0, 0.0, 0.0)
    if doc is None:
        raise SwError("Không tạo được file mới. Mở SOLIDWORKS xem có hộp thoại đang chờ không.")
    return {"title": doc.call("GetTitle"), "kind": kind, "template": template}


@mcp.tool()
def sw_open(path: str, read_only: bool = False) -> dict:
    """Mở file .sldprt, .sldasm, .slddrw trong SOLIDWORKS đang chạy."""
    p = Path(path)
    kind = next((k for k, e in EXT.items() if e == p.suffix.lower()), None)
    if kind is None:
        raise ValueError("Chỉ mở .sldprt, .sldasm, .slddrw")
    if not p.is_file():
        raise SwError(f"Không thấy file: {p}")
    app, errors, warnings = connect(), out_long(), out_long()
    doc = app.call("OpenDoc6", str(p), kind, SILENT | (COPY if read_only else 0), "", errors, warnings)
    if doc is None:
        raise SwError(f"Không mở được file (mã lỗi {errors.value}). File có thể thuộc phiên bản SOLIDWORKS mới hơn.")
    app.call("ActivateDoc3", doc.call("GetTitle"), False, 2, errors)
    return {"title": doc.call("GetTitle"), "kind": KIND_NAMES[kind], "warnings_code": warnings.value}


@mcp.tool()
def sw_save_new(path: str) -> dict:
    """Lưu file đang hiện thành file MỚI (không ghi đè); file đang mở chuyển sang tên mới. File gốc cũ không đổi."""
    _, doc, kind = _doc()
    return _save(doc, _path(path, (EXT[kind],)), SILENT)


@mcp.tool()
def sw_export(path: str) -> dict:
    """Xuất ra định dạng khác theo đuôi file, không ghi đè. Part/assembly: step, stl, x_t, igs, pdf. Drawing: pdf, dwg, dxf."""
    _, doc, kind = _doc()
    p = _path(path, EXPORTS[kind])
    doc.call("ClearSelection2", True)  # còn chọn mặt nào thì SOLIDWORKS chỉ xuất mặt đó
    out = _save(doc, p, SILENT | COPY)
    if p.suffix.lower() == ".stl":
        out["note"] = "Đơn vị STL theo cài đặt xuất STL của SOLIDWORKS. Kiểm tra lại kích thước khi in 3D."
    return out


@mcp.tool()
def sw_screenshot() -> Image:
    """Chụp khung nhìn hiện tại của SOLIDWORKS."""
    _, doc, _ = _doc()
    doc.call("ClearSelection2", True)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "view.png"
        _save(doc, p, SILENT | COPY)
        return Image(data=p.read_bytes(), format="png")


# ---------- Dựng chi tiết ----------

@mcp.tool()
def sw_sketch(plane: str, shapes: list[dict]) -> dict:
    """Vẽ sketch kín trên mặt front, top hoặc right của chi tiết. Tọa độ (mm) theo trục của sketch, gốc ở gốc tọa độ.

    shapes: {"type":"rectangle","x1":0,"y1":0,"x2":100,"y2":50}, {"type":"circle","x":0,"y":0,"d":20},
            {"type":"polygon","points":[[0,0],[50,0],[0,30]]} (tự khép kín),
            {"type":"centerline","x1":0,"y1":0,"x2":0,"y2":10} (trục xoay, đúng một đường).
    Trên mặt top, trục Y của sketch ngược chiều trục Z của mô hình. Chưa gán kích thước/ràng buộc cho sketch.
    """
    index = _choice(plane, PLANES, "plane")
    if not shapes:
        raise ValueError("Chưa có hình nào")
    todo = []
    for s in shapes:
        t = s.get("type")
        if t in ("rectangle", "centerline"):
            a = [_m(s[k]) for k in ("x1", "y1", "x2", "y2")]
            if a[:2] == a[2:] or (t == "rectangle" and (a[0] == a[2] or a[1] == a[3])):
                raise ValueError(f"Hình không có kích thước: {s}")
            todo.append(("CreateCornerRectangle" if t == "rectangle" else "CreateCenterLine", (a[0], a[1], 0.0, a[2], a[3], 0.0)))
        elif t == "circle":
            todo.append(("CreateCircleByRadius", (_m(s["x"]), _m(s["y"]), 0.0, _m(_positive(s["d"], "d")) / 2)))
        elif t == "polygon":
            pts = [(_m(x), _m(y)) for x, y in s["points"]]
            if len(pts) < 3:
                raise ValueError("polygon cần ít nhất 3 đỉnh")
            todo += [("CreateLine", (*p, 0.0, *q, 0.0)) for p, q in zip(pts, pts[1:] + pts[:1])]
        else:
            raise ValueError(f"type không hỗ trợ: {t}")
    _, doc, _ = _doc(PART)
    sm = doc.get("SketchManager")
    if sm.get("ActiveSketch") is not None:
        raise SwError("Đang mở dở một sketch. Hãy thoát sketch trong SOLIDWORKS rồi thử lại.")
    doc.call("ClearSelection2", True)
    if not _planes(doc)[index].call("Select2", False, 0):
        raise SwError(f"Không chọn được mặt {plane}")
    sm.call("InsertSketch", True)
    old = sm.get("AddToDB")
    sm.put("AddToDB", True)  # không cho SOLIDWORKS bắt điểm làm lệch tọa độ
    try:
        failed = [name for name, args in todo if sm.call(name, *args) is None]
    finally:
        sm.put("AddToDB", old)
        sm.call("InsertSketch", True)
    last = [f for f in _features(doc) if f.call("GetTypeName2") == "ProfileFeature"]
    if failed or not last:
        raise SwError(f"Không vẽ được: {', '.join(failed) or 'sketch'}. Bấm Ctrl+Z trong SOLIDWORKS để bỏ sketch dở.")
    return {"sketch": last[-1].get("Name"), "plane": plane}


def _pick_sketch(doc, name, mark=0):
    f = _find_feature(doc, name)
    if f.call("GetTypeName2") != "ProfileFeature":
        raise SwError(f"'{name}' không phải sketch")
    doc.call("ClearSelection2", True)
    if not f.call("Select2", False, mark):
        raise SwError(f"Không chọn được sketch '{name}'")


@mcp.tool()
def sw_extrude(sketch: str, depth: float, direction: str = "positive", start_offset: float = 0) -> dict:
    """Đùn sketch thành khối (mm). direction: positive, negative, symmetric (depth là tổng). start_offset: dời mặt bắt đầu khỏi mặt sketch.

    Kết quả có thể tích và hộp bao: đối chiếu để biết khối nằm đúng phía chưa.
    """
    depth = _m(_positive(depth, "depth"))
    if direction not in ("positive", "negative", "symmetric"):
        raise ValueError("direction phải là positive, negative hoặc symmetric")
    _, doc, _ = _doc(PART)
    before = _volume(doc)
    _pick_sketch(doc, sketch)
    end = MID_PLANE if direction == "symmetric" else BLIND
    f = doc.get("FeatureManager").call(
        "FeatureExtrusion3", True, False, direction == "negative", end, 0, depth, 0.0, False, False, False, False, 0.0, 0.0,
        False, False, False, False, True, True, True, 3 if start_offset else 0, abs(_m(start_offset)), start_offset < 0)
    return _built(doc, f, before, True, "khối đùn")


@mcp.tool()
def sw_cut(sketch: str, depth: float = 0) -> dict:
    """Đùn cắt theo sketch. depth=0 là cắt xuyên hết cả hai phía. depth>0: tự thử hai hướng, giữ hướng cắt vào vật liệu."""
    if depth < 0:
        raise ValueError("depth không được âm")
    _, doc, _ = _doc(PART)
    before = _volume(doc)
    if not before:
        raise SwError("Chi tiết chưa có khối đặc để cắt.")
    through = depth == 0
    cond, d = (THROUGH_ALL, 0.01) if through else (BLIND, _m(depth))
    error = None
    for reverse in (False,) if through else (False, True):
        _pick_sketch(doc, sketch)
        f = doc.get("FeatureManager").call(
            "FeatureCut4", not through, False, reverse, cond, cond if through else 0, d, d, False, False, False, False, 0.0, 0.0,
            False, False, False, False, False, True, True, True, True, False, 0, 0.0, False, False)
        try:
            return _built(doc, f, before, False, "khối cắt")
        except SwError as err:
            error = err
    raise error


@mcp.tool()
def sw_revolve(sketch: str, angle: float = 360, cut: bool = False) -> dict:
    """Xoay sketch quanh đường centerline duy nhất trong sketch (độ). cut=true là xoay cắt."""
    if not 0 < angle <= 360:
        raise ValueError("angle phải từ 0 đến 360")
    _, doc, _ = _doc(PART)
    before = _volume(doc)
    _pick_sketch(doc, sketch)
    f = doc.get("FeatureManager").call(
        "FeatureRevolve2", True, True, False, cut, False, False, 0, 0, math.radians(angle), 0.0, False, False, 0.0, 0.0,
        0, 0.0, 0.0, True, True, True)
    return _built(doc, f, before, not cut, "khối xoay")


@mcp.tool()
def sw_list_edges() -> list[dict]:
    """Liệt kê cạnh của chi tiết: loại, hai đầu, điểm giữa (mm). Dùng 'pick' của cạnh cho sw_fillet, sw_chamfer."""
    _, doc, _ = _doc(PART)
    out = []
    for body in doc.call("GetBodies2", 0, True) or ():
        for e in body.call("GetEdges") or ():
            curve, a, b = e.call("GetCurve"), e.call("GetStartVertex"), e.call("GetEndVertex")
            if curve.call("IsCircle"):
                c = curve.get("CircleParams")  # tâm xyz, trục xyz, bán kính
                item = {"kind": "circle" if a is None else "arc", "center": [_mm(v) for v in c[:3]], "radius": _mm(c[6])}
            else:
                item = {"kind": "line" if curve.call("IsLine") else "curve"}
            if a is not None:
                item["start"], item["end"] = ([_mm(v) for v in p.call("GetPoint")] for p in (a, b))
            # Lấy điểm giữa cạnh, tránh đỉnh góc vì ở đó dễ chọn nhầm sang cạnh bên.
            u = e.call("GetCurveParams3")
            item["pick"] = [_mm(v) for v in e.call("Evaluate", (u.get("UMinValue") + u.get("UMaxValue")) / 2)[:3]]
            out.append(item)
    return out


def _pick_edges(doc, picks):
    if not picks:
        raise ValueError("Chưa chọn cạnh nào")
    doc.call("ClearSelection2", True)
    for i, p in enumerate(picks):
        if not doc.get("Extension").call("SelectByID2", "", "EDGE", *(_m(v) for v in p), i > 0, 1, NOTHING, 0):
            raise SwError(f"Không chọn được cạnh tại {p}. Lấy điểm 'pick' từ sw_list_edges.")


@mcp.tool()
def sw_fillet(picks: list[list[float]], radius: float) -> dict:
    """Bo tròn các cạnh đi qua các điểm picks ([[x,y,z],...] mm, lấy từ sw_list_edges)."""
    r = _m(_positive(radius, "radius"))
    _, doc, _ = _doc(PART)
    before = _volume(doc)
    _pick_edges(doc, picks)
    # 195 = lan theo cạnh tiếp tuyến + bán kính đều + bo cạnh liền kề + giữ chi tiết nhỏ
    f = doc.get("FeatureManager").call("FeatureFillet3", 195, r, 0.0, 0.0, 0, 0, 0, *([EMPTY] * 7))
    return _built(doc, f, before, None, "góc bo")


@mcp.tool()
def sw_chamfer(picks: list[list[float]], distance: float, angle: float = 45) -> dict:
    """Vát các cạnh đi qua các điểm picks ([[x,y,z],...] mm, lấy từ sw_list_edges): khoảng cách và góc (độ)."""
    d = _m(_positive(distance, "distance"))
    if not 0 < angle < 90:
        raise ValueError("angle phải từ 0 đến 90")
    _, doc, _ = _doc(PART)
    before = _volume(doc)
    _pick_edges(doc, picks)
    f = doc.get("FeatureManager").call("InsertFeatureChamfer", 4, 1, d, math.radians(angle), 0.0, 0.0, 0.0, 0.0)
    return _built(doc, f, before, None, "góc vát")


# ---------- Đọc, sửa thông số ----------

@mcp.tool()
def sw_list_features() -> list[dict]:
    """Cây thư mục (FeatureManager): tên và loại từng mục."""
    _, doc, _ = _doc()
    return [{"name": f.get("Name"), "type": f.call("GetTypeName2")} for f in _features(doc)]


@mcp.tool()
def sw_list_dimensions() -> list[dict]:
    """Danh sách kích thước trong mô hình: tên đầy đủ (vd D1@Boss-Extrude1) và giá trị (mm hoặc độ)."""
    _, doc, _ = _doc(PART, ASSEMBLY)
    out, seen = [], set()
    for f in _features(doc):
        dd = f.call("GetFirstDisplayDimension")
        while dd is not None:
            d = dd.call("GetDimension2", 0)
            name = "@".join(d.get("FullName").split("@")[:2])
            if name not in seen:
                seen.add(name)
                kind, v = d.call("GetType"), d.get("SystemValue")
                out.append({"name": name, "value": _mm(v) if kind == 0 else round(math.degrees(v), 4) if kind == 1 else v,
                            "unit": {0: "mm", 1: "deg"}.get(kind, "")})
            dd = f.call("GetNextDisplayDimension", dd)
    return out


@mcp.tool()
def sw_set_dimension(name: str, value: float) -> dict:
    """Đổi một kích thước (mm hoặc độ, theo sw_list_dimensions) rồi dựng lại mô hình. Dựng lỗi thì trả về giá trị cũ."""
    _, doc, kind = _doc(PART, ASSEMBLY)
    d = doc.call("Parameter", name)
    if d is None:
        raise SwError(f"Không có kích thước '{name}'. Gọi sw_list_dimensions để xem tên.")
    t, old = d.call("GetType"), d.get("SystemValue")
    new = _m(value) if t == 0 else math.radians(value) if t == 1 else value
    d.put("SystemValue", new)
    ok = doc.call("EditRebuild3")
    if not ok or abs(d.get("SystemValue") - new) > 1e-9:
        d.put("SystemValue", old)
        doc.call("EditRebuild3")
        raise SwError(f"Mô hình không dựng lại được với {name} = {value:g}, đã trả về giá trị cũ.")
    back = {0: _mm(old), 1: round(math.degrees(old), 4)}.get(t, old)
    return {"name": name, "old": back, "new": value, **(_state(doc) if kind == PART else {})}


@mcp.tool()
def sw_get_properties() -> dict:
    """Đọc Custom Properties của file đang hiện."""
    _, doc, _ = _doc()
    pm = doc.get("Extension").get("CustomPropertyManager", "")
    return {n: pm.call("Get", n) for n in pm.call("GetNames") or ()}


@mcp.tool()
def sw_set_property(name: str, value: str) -> dict:
    """Ghi một Custom Property dạng chữ (vd Description, PartNo). Trả về giá trị cũ và mới."""
    if not name.strip():
        raise ValueError("Chưa có tên property")
    _, doc, _ = _doc()
    pm = doc.get("Extension").get("CustomPropertyManager", "")
    old = pm.call("Get", name) if name in (pm.call("GetNames") or ()) else None
    pm.call("Add3", name, 30, str(value), 1)
    new = pm.call("Get", name)
    if new != str(value):
        raise SwError(f"SOLIDWORKS không ghi được property '{name}'")
    return {"name": name, "old": old, "new": new}


@mcp.tool()
def sw_set_material(material: str, database: str = "SOLIDWORKS Materials") -> dict:
    """Gán vật liệu cho chi tiết, tên đúng như trong thư viện vật liệu của SOLIDWORKS (vd 'Plain Carbon Steel')."""
    _, doc, _ = _doc(PART)
    doc.call("SetMaterialPropertyName2", "", database, material)
    now = doc.call("GetMaterialPropertyName2", "", out_text())
    if (now or "").lower() != material.lower():
        raise SwError(f"Không gán được '{material}'. Kiểm tra tên trong thư viện '{database}'.")
    return {"material": now, **sw_mass_properties()}


@mcp.tool()
def sw_mass_properties() -> dict:
    """Khối lượng (kg), thể tích (mm3), diện tích (mm2), trọng tâm (mm), khối lượng riêng (kg/m3) để kiểm tra vật liệu."""
    _, doc, _ = _doc(PART, ASSEMBLY)
    v = _mass(doc)
    if not v:
        raise SwError("Mô hình chưa có khối đặc.")
    density = v[5] / v[3] if v[3] else 0
    out = {"mass_kg": round(v[5], 6), "volume_mm3": round(v[3] * 1e9, 3), "area_mm2": round(v[4] * 1e6, 3),
           "center_mm": [_mm(c) for c in v[:3]], "density_kg_m3": round(density, 2)}
    if abs(density - 1000) < 0.01:
        out["warning"] = "Khối lượng riêng 1000 kg/m3: có thể chưa gán vật liệu, khối lượng chưa dùng được."
    return out


# ---------- Lắp ráp ----------

def _component(doc, name):
    comps = {c.get("Name2"): c for c in doc.call("GetComponents", True) or ()}
    if name not in comps:
        raise SwError(f"Không có component '{name}'. Đang có: {', '.join(comps) or 'chưa có gì'}")
    return comps[name]


@mcp.tool()
def sw_add_component(path: str, x: float = 0, y: float = 0, z: float = 0) -> dict:
    """Chèn chi tiết/cụm (file đã lưu) vào assembly đang hiện, tâm đặt tại x, y, z (mm). Component đầu tiên thường tự cố định."""
    p = Path(path)
    kind = next((k for k in (PART, ASSEMBLY) if EXT[k] == p.suffix.lower()), None)
    if kind is None or not p.is_file():
        raise SwError(f"Cần file .sldprt hoặc .sldasm có thật: {p}")
    app, doc, _ = _doc(ASSEMBLY)
    title, errors, warnings = doc.call("GetTitle"), out_long(), out_long()
    # AddComponent5 chỉ nhận file đã nạp vào bộ nhớ; mở xong phải quay lại cửa sổ assembly.
    if app.call("OpenDoc6", str(p), kind, SILENT, "", errors, warnings) is None:
        raise SwError(f"Không mở được file để chèn (mã {errors.value}): {p}")
    app.call("ActivateDoc3", title, False, 2, errors)
    c = doc.call("AddComponent5", str(p), 0, "", False, "", _m(x), _m(y), _m(z))
    if c is None:
        raise SwError(f"Không chèn được {p.name}")
    return {"component": c.get("Name2"), "fixed": c.call("IsFixed")}


@mcp.tool()
def sw_list_components(top_level: bool = True) -> list[dict]:
    """Danh sách component: tên, file, configuration, gốc tọa độ (mm), cố định, ẩn chìm (suppressed)."""
    _, doc, _ = _doc(ASSEMBLY)
    out = []
    for c in doc.call("GetComponents", top_level) or ():
        item = {"name": c.get("Name2"), "path": c.call("GetPathName"), "configuration": c.get("ReferencedConfiguration"),
                "suppressed": c.call("IsSuppressed"), "fixed": c.call("IsFixed")}
        t = c.get("Transform2")
        if t is not None:
            item["origin_mm"] = [_mm(v) for v in t.get("ArrayData")[9:12]]
        out.append(item)
    return out


@mcp.tool()
def sw_mate_planes(component_a: str, plane_a: str, component_b: str, plane_b: str, mate: str = "coincident",
                   distance: float = 0, align: str = "closest", flip: bool = False) -> dict:
    """Ghép hai mặt chuẩn (front/top/right) của hai component. Bỏ trống component_b để ghép với mặt chuẩn của assembly.

    mate: coincident, parallel, distance (mm). align: aligned, anti_aligned, closest.
    """
    kind, al = _choice(mate, MATES, "mate"), _choice(align, ALIGN, "align")
    ia, ib = _choice(plane_a, PLANES, "plane_a"), _choice(plane_b, PLANES, "plane_b")
    if mate == "distance":
        _positive(distance, "distance")
    _, doc, _ = _doc(ASSEMBLY)
    a = _planes(_component(doc, component_a))[ia]
    b = _planes(_component(doc, component_b) if component_b else doc)[ib]
    doc.call("ClearSelection2", True)
    if not a.call("Select2", False, 1) or not b.call("Select2", True, 1):
        raise SwError("Không chọn được hai mặt để ghép")
    d, error = _m(distance), out_long()
    m = doc.call("AddMate5", kind, al, flip, d, d, d, 0.0, 0.0, 0.0, 0.0, 0.0, False, False, 0, error)
    doc.call("ClearSelection2", True)
    if m is None:
        raise SwError(f"SOLIDWORKS không ghép được (mã {error.value}). Có thể component đã đủ ràng buộc hoặc ràng buộc mâu thuẫn.")
    doc.call("EditRebuild3")
    return {"mate": mate, "components": [c for c in sw_list_components() if c["name"] in (component_a, component_b)]}


@mcp.tool()
def sw_bom() -> dict:
    """Bảng vật tư đếm từ mô hình lắp ráp: chi tiết (part) ở mọi cấp, gộp theo file + configuration. Bỏ phần suppressed và Exclude from BOM."""
    _, doc, _ = _doc(ASSEMBLY)
    comps = [(c.get("Name2"), c.call("GetPathName"), c.get("ReferencedConfiguration"), c.call("IsSuppressed") or c.get("ExcludeFromBOM"))
             for c in doc.call("GetComponents", False) or ()]
    skipped = {n for n, *_, skip in comps if skip}
    rows = {}
    for name, path, config, _ in comps:
        parts = name.split("/")  # tên cấp dưới có dạng cụm-1/chi tiết-2
        if any("/".join(parts[:i + 1]) in skipped for i in range(len(parts))) or not path.lower().endswith(".sldprt"):
            continue
        row = rows.setdefault((path.lower(), config), {"part": Path(path).stem, "configuration": config, "quantity": 0, "path": path})
        row["quantity"] += 1
    return {"rows": sorted(rows.values(), key=lambda r: r["part"]), "skipped": sorted(skipped)}


# ---------- Bản vẽ ----------

@mcp.tool()
def sw_add_standard_views(model_path: str, projection: str = "first") -> dict:
    """Đặt 3 hình chiếu chuẩn của một file đã lưu vào drawing đang hiện. projection: first (góc thứ nhất, quen dùng ở Việt Nam) hoặc third."""
    if projection not in ("first", "third"):
        raise ValueError("projection phải là first hoặc third")
    p = Path(model_path)
    if p.suffix.lower() not in (EXT[PART], EXT[ASSEMBLY]) or not p.is_file():
        raise SwError(f"Cần file .sldprt hoặc .sldasm đã lưu: {p}")
    _, doc, _ = _doc(DRAWING)
    if not doc.call("Create1stAngleViews2" if projection == "first" else "Create3rdAngleViews2", str(p)):
        raise SwError("Không tạo được hình chiếu. Thử mở file mô hình trong SOLIDWORKS trước.")
    return {"views": _views(doc)}


def _views(doc):
    return [{"name": v.call("GetName2"), "scale": round(v.get("ScaleDecimal"), 6)} for v in doc.call("GetCurrentSheet").call("GetViews") or ()]


@mcp.tool()
def sw_drawing_scale(numerator: float, denominator: float) -> dict:
    """Đặt tỷ lệ tờ bản vẽ, ví dụ 1 và 5 là 1:5."""
    _, doc, _ = _doc(DRAWING)
    sheet = doc.call("GetCurrentSheet")
    if not sheet.call("SetScale", _positive(numerator, "numerator"), _positive(denominator, "denominator"), True, False):
        raise SwError("Không đổi được tỷ lệ tờ")
    doc.call("EditRebuild3")
    return {"scale": f"{numerator:g}:{denominator:g}", "views": _views(doc)}


# ---------- Cần xác nhận ----------

@mcp.tool()
def sw_delete_feature(name: str, confirmed: bool = False) -> str:
    """Xóa một mục trong cây thư mục (và sketch bên trong nó). CHỈ đặt confirmed=true sau khi người dùng đồng ý."""
    _, doc, _ = _doc()
    f = _find_feature(doc, name)
    if not confirmed:
        raise SwError(f"Sắp xóa '{f.get('Name')}' ({f.call('GetTypeName2')}). Hỏi người dùng, đồng ý thì gọi lại với confirmed=true.")
    doc.call("ClearSelection2", True)
    if not f.call("Select2", False, 0) or not doc.get("Extension").call("DeleteSelection2", 2):
        raise SwError(f"SOLIDWORKS không xóa được '{name}'. Có thể mục khác đang phụ thuộc vào nó.")
    return f"Đã xóa {name}. Bấm Ctrl+Z trong SOLIDWORKS nếu muốn lấy lại."


@mcp.tool()
def sw_run_python(code: str, confirmed: bool = False) -> str:
    """Chạy mã Python tự do khi không công cụ nào khác làm được. CHỈ đặt confirmed=true sau khi người dùng đã xem mã và đồng ý.

    Biến có sẵn: app, doc (file đang hiện hoặc None), out_long, out_bool, out_text, NOTHING. Gọi: obj.get('Ten'), obj.call('Ham', ...), obj.put('Ten', v).
    Đơn vị gốc của API: mét, radian. Dùng print() để trả kết quả.
    """
    if not confirmed:
        raise SwError("Mã tự do có thể sửa hoặc xóa dữ liệu. Hãy cho người dùng xem mã, đồng ý thì gọi lại với confirmed=true.")
    app, out = connect(), io.StringIO()
    with contextlib.redirect_stdout(out):
        exec(code, {"app": app, "doc": app.get("ActiveDoc"), "out_long": out_long, "out_bool": out_bool, "out_text": out_text, "NOTHING": NOTHING})
    return out.getvalue() or "(không có kết quả in ra)"


if __name__ == "__main__":
    mcp.run()
