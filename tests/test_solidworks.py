"""Kiểm tra giả lập (unittest) cho C:\\HP-MCP-SolidWorks\\server.py + sw_com.py.

Thay server.connect bằng lớp giả có get/call/put/has/items (ném AttributeError nếu tên chưa khai báo).
Chạy trong thư mục đã giải nén: python -m unittest discover -s tests
"""
import importlib.util
import math
import sys
import tempfile
import unittest
from pathlib import Path

_PARENT = Path(__file__).resolve().parent.parent
_SRC = _PARENT if (_PARENT / "server.py").is_file() else Path(r"C:\HP-MCP-SolidWorks")
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import sw_com  # noqa: E402

_spec = importlib.util.spec_from_file_location("hp_solidworks_server", _SRC / "server.py")
server = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(server)


class FakeCom:
    """Lớp giả giống sw_com.Com: gọi/đọc/ghi tên không khai báo sẽ ném AttributeError."""

    _props = ()
    _methods = ()
    _writable = ()

    def get(self, name, *args):
        if name not in self._props:
            raise AttributeError(f"{type(self).__name__}.get không có '{name}'")
        attr = getattr(self, f"_get_{name}", None)
        if attr is not None:
            return attr(*args)
        return getattr(self, name)

    def call(self, name, *args):
        if name not in self._methods:
            raise AttributeError(f"{type(self).__name__}.call không có '{name}'")
        return getattr(self, f"_call_{name}")(*args)

    def put(self, name, value, *index):
        if name not in self._writable:
            raise AttributeError(f"{type(self).__name__}.put không có '{name}'")
        attr = getattr(self, f"_put_{name}", None)
        if attr is not None:
            attr(value, *index)
        else:
            setattr(self, name, value)

    def has(self, name):
        return name in self._props or name in self._methods or name in self._writable

    def items(self):
        # SolidWorks đánh số 1..Count
        for i in range(1, self.get("Count") + 1):
            yield self.get("Item", i)


def _box_volume(box):
    if box is None:
        return 0.0
    dx = max(0.0, box[3] - box[0])
    dy = max(0.0, box[4] - box[1])
    dz = max(0.0, box[5] - box[2])
    return dx * dy * dz


def _box_intersect(a, b):
    inter = [
        max(a[0], b[0]), max(a[1], b[1]), max(a[2], b[2]),
        min(a[3], b[3]), min(a[4], b[4]), min(a[5], b[5]),
    ]
    return inter if _box_volume(inter) > 0 else None


class FakeFeature(FakeCom):
    _props = ("Name",)
    _methods = ("GetTypeName2", "GetNextFeature", "Select2", "GetErrorCode2", "GetFirstDisplayDimension", "GetNextDisplayDimension")

    def __init__(self, doc, name, ftype, *, sketch_data=None, error_code=0, is_warning=False, display_dims=None, delta_vol=0.0):
        self.doc = doc
        self.Name = name
        self.ftype = ftype
        self.sketch_data = sketch_data
        self.error_code = error_code
        self.is_warning = is_warning
        self.display_dims = list(display_dims or [])
        self.delta_vol = delta_vol

    def _call_GetTypeName2(self):
        return self.ftype

    def _call_GetNextFeature(self):
        feats = self.doc.features
        try:
            idx = feats.index(self)
        except ValueError:
            return None
        return feats[idx + 1] if idx + 1 < len(feats) else None

    def _call_Select2(self, append, mark):
        if not append:
            self.doc.selected.clear()
        self.doc.selected.append(self)
        return True

    def _call_GetErrorCode2(self, warn_byref):
        warn_byref.value = self.is_warning
        return self.error_code

    def _call_GetFirstDisplayDimension(self):
        return self.display_dims[0] if self.display_dims else None

    def _call_GetNextDisplayDimension(self, current):
        idx = self.display_dims.index(current)
        return self.display_dims[idx + 1] if idx + 1 < len(self.display_dims) else None


class FakeDimension(FakeCom):
    _props = ("FullName", "SystemValue")
    _methods = ("GetType",)
    _writable = ("SystemValue",)

    def __init__(self, full_name, dim_type, value, accept_change=True):
        self.FullName = full_name
        self.dim_type = dim_type  # 0=length(m), 1=angle(rad)
        self._value = float(value)
        self.accept_change = accept_change

    def _call_GetType(self):
        return self.dim_type

    def _get_SystemValue(self):
        return self._value

    def _put_SystemValue(self, value):
        if self.accept_change:
            self._value = float(value)


class FakeDisplayDim(FakeCom):
    _methods = ("GetDimension2",)

    def __init__(self, dim):
        self.dim = dim

    def _call_GetDimension2(self, index):
        return self.dim


class FakeSketchManager(FakeCom):
    _props = ("ActiveSketch", "AddToDB")
    _methods = ("InsertSketch", "CreateCornerRectangle", "CreateCircleByRadius", "CreateLine", "CreateCenterLine")
    _writable = ("AddToDB",)

    def __init__(self, doc):
        self.doc = doc
        self.ActiveSketch = None
        self.AddToDB = False
        self.calls = []
        self.add_to_db_during_draw = []
        self._current = None

    def _call_InsertSketch(self, update):
        if self.ActiveSketch is None:
            plane = self.doc.selected[-1] if self.doc.selected else None
            self.doc.sketch_seq += 1
            self._current = {"plane": plane.Name if plane else "Front Plane", "rects": [], "circles": [], "lines": [], "centerlines": []}
            self.ActiveSketch = self._current
        else:
            name = f"Sketch{self.doc.sketch_seq}"
            self.doc.features.append(FakeFeature(self.doc, name, "ProfileFeature", sketch_data=self._current))
            self.ActiveSketch = None
            self._current = None
        return True

    def _call_CreateCornerRectangle(self, x1, y1, z1, x2, y2, z2):
        self.add_to_db_during_draw.append(self.AddToDB)
        self.calls.append(("CreateCornerRectangle", (x1, y1, z1, x2, y2, z2)))
        self._current["rects"].append((x1, y1, x2, y2))
        return object()

    def _call_CreateCircleByRadius(self, x, y, z, r):
        self.add_to_db_during_draw.append(self.AddToDB)
        self.calls.append(("CreateCircleByRadius", (x, y, z, r)))
        self._current["circles"].append((x, y, r))
        return object()

    def _call_CreateLine(self, x1, y1, z1, x2, y2, z2):
        self.add_to_db_during_draw.append(self.AddToDB)
        self.calls.append(("CreateLine", (x1, y1, z1, x2, y2, z2)))
        self._current["lines"].append((x1, y1, x2, y2))
        return object()

    def _call_CreateCenterLine(self, x1, y1, z1, x2, y2, z2):
        self.add_to_db_during_draw.append(self.AddToDB)
        self.calls.append(("CreateCenterLine", (x1, y1, z1, x2, y2, z2)))
        self._current["centerlines"].append((x1, y1, x2, y2))
        return object()


class FakeFeatureManager(FakeCom):
    _methods = ("FeatureExtrusion3", "FeatureCut4", "FeatureRevolve2", "FeatureFillet3", "InsertFeatureChamfer")

    def __init__(self, doc):
        self.doc = doc
        self.last_calls = []

    def _sketch_rect_to_prism(self, sketch, depth, reverse, mid_plane, start_offset, start_reverse):
        x1, y1, x2, y2 = sketch["rects"][0]
        xa, xb = min(x1, x2), max(x1, x2)
        ya, yb = min(y1, y2), max(y1, y2)
        off = -start_offset if start_reverse else start_offset
        if mid_plane:
            z0, z1 = off - depth / 2, off + depth / 2
        elif reverse:
            z0, z1 = off - depth, off
        else:
            z0, z1 = off, off + depth
        plane = sketch["plane"]
        if plane == "Front Plane":
            return [xa, ya, z0, xb, yb, z1]
        if plane == "Top Plane":
            return [xa, z0, -yb, xb, z1, -ya]
        return [z0, ya, -xb, z1, yb, -xa]

    def _call_FeatureExtrusion3(self, *args):
        # args[2] = Flip/reverse, args[3] = T1 (0=BLIND, 6=MID_PLANE), args[5] = D1,
        # args[20] = T0 (3=offset), args[21] = StartOffset, args[22] = FlipStartOffset
        reverse, end_cond, depth = args[2], args[3], args[5]
        start_offset = args[21] if args[20] else 0.0
        start_reverse = args[22]
        self.last_calls.append(("FeatureExtrusion3", args))
        sk_feat = self.doc.selected[-1]
        prism = self._sketch_rect_to_prism(sk_feat.sketch_data, depth, reverse, end_cond == server.MID_PLANE, start_offset, start_reverse)
        dv = _box_volume(prism)
        self.doc.feat_seq += 1
        feat = FakeFeature(
            self.doc, f"Boss-Extrude{self.doc.feat_seq}", "Extrusion",
            error_code=self.doc.next_error_code, is_warning=self.doc.next_is_warning, delta_vol=dv,
        )
        self.doc.features.append(feat)
        self.doc.volume_m3 += dv
        self.doc.box = prism if self.doc.box is None else [
            min(self.doc.box[0], prism[0]), min(self.doc.box[1], prism[1]), min(self.doc.box[2], prism[2]),
            max(self.doc.box[3], prism[3]), max(self.doc.box[4], prism[4]), max(self.doc.box[5], prism[5]),
        ]
        self.doc.solid_box = list(self.doc.box)
        return feat

    def _call_FeatureCut4(self, *args):
        # args[0]=Sd, args[2]=Flip(reverse), args[3]=T1, args[5]=D1
        through = (args[3] == server.THROUGH_ALL)
        reverse, depth = args[2], args[5]
        self.last_calls.append(("FeatureCut4", {"through": through, "reverse": reverse, "depth": depth}))
        sk_feat = self.doc.selected[-1]
        d = 10.0 if through else depth
        prism = self._sketch_rect_to_prism(sk_feat.sketch_data, d, reverse, through, 0.0, False)
        inter = _box_intersect(self.doc.solid_box, prism) if self.doc.solid_box else None
        dv = _box_volume(inter)
        self.doc.cut_seq += 1
        feat = FakeFeature(
            self.doc, f"Cut-Extrude{self.doc.cut_seq}", "ICE",
            error_code=self.doc.next_error_code, is_warning=self.doc.next_is_warning, delta_vol=-dv,
        )
        self.doc.features.append(feat)
        self.doc.volume_m3 = max(0.0, self.doc.volume_m3 - dv)
        return feat

    def _call_FeatureRevolve2(self, *args):
        # args[3] = is_cut, args[8] = angle (rad)
        is_cut, angle_rad = args[3], args[8]
        self.last_calls.append(("FeatureRevolve2", {"is_cut": is_cut, "angle_rad": angle_rad}))
        dv = 1e-6 * (angle_rad / (2 * math.pi))
        self.doc.feat_seq += 1
        feat = FakeFeature(self.doc, f"Revolve{self.doc.feat_seq}", "Revolution", delta_vol=-dv if is_cut else dv)
        self.doc.features.append(feat)
        self.doc.volume_m3 = max(0.0, self.doc.volume_m3 + feat.delta_vol)
        return feat

    def _call_InsertFeatureChamfer(self, *args):
        # args[2] = distance(m), args[3] = angle(rad)
        dist, angle_rad = args[2], args[3]
        self.last_calls.append(("InsertFeatureChamfer", {"distance_m": dist, "angle_rad": angle_rad}))
        # Diện tích tam giác vát = 0.5 * d * (d * tan(angle)), chiều dài cạnh giả định 0.1 m
        dv = -0.5 * dist * (dist * math.tan(angle_rad)) * 0.1
        self.doc.feat_seq += 1
        feat = FakeFeature(self.doc, f"Chamfer{self.doc.feat_seq}", "Chamfer", delta_vol=dv)
        self.doc.features.append(feat)
        self.doc.volume_m3 = max(0.0, self.doc.volume_m3 + dv)
        return feat

    def _call_FeatureFillet3(self, *args):
        self.last_calls.append(("FeatureFillet3", args))
        dv = -1e-7
        self.doc.feat_seq += 1
        feat = FakeFeature(self.doc, f"Fillet{self.doc.feat_seq}", "Fillet", delta_vol=dv)
        self.doc.features.append(feat)
        self.doc.volume_m3 = max(0.0, self.doc.volume_m3 + dv)
        return feat


class FakeExtension(FakeCom):
    _methods = ("GetMassProperties2", "DeleteSelection2", "SaveAs", "SelectByID2")

    def __init__(self, doc):
        self.doc = doc
        self.delete_calls = 0
        self.save_calls = []

    def _call_GetMassProperties2(self, accuracy, status_byref, use_selected):
        status_byref.value = 0
        if self.doc.volume_m3 <= 0:
            return None
        v = self.doc.volume_m3
        if self.doc.box:
            cx = (self.doc.box[0] + self.doc.box[3]) / 2
            cy = (self.doc.box[1] + self.doc.box[4]) / 2
            cz = (self.doc.box[2] + self.doc.box[5]) / 2
            dx = self.doc.box[3] - self.doc.box[0]
            dy = self.doc.box[4] - self.doc.box[1]
            dz = self.doc.box[5] - self.doc.box[2]
            area = 2 * (dx * dy + dy * dz + dx * dz)
        else:
            cx = cy = cz = 0.0
            area = 0.0
        mass = v * self.doc.density_kg_m3
        return [cx, cy, cz, v, area, mass]

    def _call_DeleteSelection2(self, options):
        self.delete_calls += 1
        for f in list(self.doc.selected):
            if f in self.doc.features:
                self.doc.features.remove(f)
                self.doc.volume_m3 = max(0.0, self.doc.volume_m3 - f.delta_vol)
                self.doc.deleted_names.append(f.Name)
        self.doc.selected.clear()
        return True

    def _call_SaveAs(self, path, version, options, export_data, errors_byref, warnings_byref):
        errors_byref.value = 0
        warnings_byref.value = 0
        self.save_calls.append((path, options))
        Path(path).write_bytes(b"FAKE-SW")
        return True

    def _call_SelectByID2(self, name, kind, x, y, z, append, mark, callout, select_option):
        return True


class FakeCurve(FakeCom):
    _props = ("CircleParams",)
    _methods = ("IsCircle", "IsLine")

    def __init__(self, *, circle_params=None, is_line=False):
        self._circle = circle_params
        self._is_line = is_line

    def _call_IsCircle(self):
        return self._circle is not None

    def _call_IsLine(self):
        return self._is_line

    def _get_CircleParams(self):
        if self._circle is None:
            raise AttributeError("Không phải đường tròn")
        return self._circle


class FakeVertex(FakeCom):
    _methods = ("GetPoint",)

    def __init__(self, pt):
        self.pt = pt

    def _call_GetPoint(self):
        return self.pt


class FakeEdge(FakeCom):
    _methods = ("GetCurve", "GetStartVertex", "GetEndVertex")

    def __init__(self, curve, start=None, end=None):
        self.curve = curve
        self.start = start
        self.end = end

    def _call_GetCurve(self):
        return self.curve

    def _call_GetStartVertex(self):
        return self.start

    def _call_GetEndVertex(self):
        return self.end


class FakeBody(FakeCom):
    _methods = ("GetEdges",)

    def __init__(self, edges):
        self.edges = edges

    def _call_GetEdges(self):
        return self.edges


class FakeComponent(FakeCom):
    _props = ("Name2", "ReferencedConfiguration", "ExcludeFromBOM")
    _methods = ("GetPathName", "IsSuppressed", "IsFixed")

    def __init__(self, name, path, config="Default", suppressed=False, exclude=False, fixed=False):
        self.Name2 = name
        self._path = path
        self.ReferencedConfiguration = config
        self._suppressed = suppressed
        self.ExcludeFromBOM = exclude
        self._fixed = fixed

    def _call_GetPathName(self):
        return self._path

    def _call_IsSuppressed(self):
        return self._suppressed

    def _call_IsFixed(self):
        return self._fixed


class FakeDoc(FakeCom):
    _props = ("Extension", "SketchManager", "FeatureManager")
    _methods = (
        "GetType", "GetTitle", "FirstFeature", "ClearSelection2", "GetPartBox",
        "Parameter", "EditRebuild3", "GetBodies2", "GetComponents",
        "SetMaterialPropertyName2", "GetMaterialPropertyName2",
    )

    def __init__(self, kind=server.PART, title="Part1.SLDPRT", density=1000.0):
        self.kind = kind
        self.title = title
        self.density_kg_m3 = density
        self.material = ""
        self.volume_m3 = 0.0
        self.box = None
        self.solid_box = None
        self.selected = []
        self.deleted_names = []
        self.sketch_seq = 0
        self.feat_seq = 0
        self.cut_seq = 0
        self.next_error_code = 0
        self.next_is_warning = False
        self.rebuild_ok = True
        self.rebuild_calls = 0
        self.params = {}
        self.bodies = []
        self.components = []
        self.features = [
            FakeFeature(self, "Front Plane", "RefPlane"),
            FakeFeature(self, "Top Plane", "RefPlane"),
            FakeFeature(self, "Right Plane", "RefPlane"),
        ]
        self.Extension = FakeExtension(self)
        self.SketchManager = FakeSketchManager(self)
        self.FeatureManager = FakeFeatureManager(self)

    def _call_GetType(self):
        return self.kind

    def _call_GetTitle(self):
        return self.title

    def _call_FirstFeature(self):
        return self.features[0] if self.features else None

    def _call_ClearSelection2(self, all_sel):
        self.selected.clear()
        return True

    def _call_GetPartBox(self, use_sheet):
        return self.box

    def _call_Parameter(self, name):
        return self.params.get(name)

    def _call_EditRebuild3(self):
        self.rebuild_calls += 1
        return self.rebuild_ok

    def _call_GetBodies2(self, body_type, visible_only):
        return self.bodies

    def _call_GetComponents(self, top_level):
        return self.components

    def _call_SetMaterialPropertyName2(self, config, database, name):
        self.material = name
        self.material_call = (config, database, name)
        if name.lower() == "plain carbon steel":
            self.density_kg_m3 = 7850.0

    def _call_GetMaterialPropertyName2(self, config, db_out_byref):
        db_out_byref.value = "SOLIDWORKS Materials"
        return self.material


class FakeSwApp(FakeCom):
    _props = ("ActiveDoc",)
    _methods = ("RevisionNumber", "GetDocuments")

    def __init__(self, doc):
        self.ActiveDoc = doc

    def _call_RevisionNumber(self):
        return "32.0.0"

    def _call_GetDocuments(self):
        return [self.ActiveDoc] if self.ActiveDoc else []


class TestSolidWorksMcp(unittest.TestCase):
    def setUp(self):
        self.orig_connect = server.connect
        self.doc = FakeDoc(kind=server.PART)
        self.app = FakeSwApp(self.doc)
        server.connect = lambda: self.app

    def tearDown(self):
        server.connect = self.orig_connect

    def test_01_sketch_mm_to_m_and_add_to_db_restored(self):
        res = server.sw_sketch("front", [
            {"type": "rectangle", "x1": 0, "y1": 0, "x2": 100, "y2": 50},
            {"type": "circle", "x": 10, "y": 20, "d": 30},
            {"type": "polygon", "points": [[0, 0], [50, 0], [0, 30]]},
        ])
        self.assertEqual(res["sketch"], "Sketch1")
        calls = self.doc.SketchManager.calls
        # 100 mm = 0.1 m, 50 mm = 0.05 m
        self.assertEqual(calls[0], ("CreateCornerRectangle", (0.0, 0.0, 0.0, 0.1, 0.05, 0.0)))
        # d = 30 mm -> r = 15 mm = 0.015 m
        self.assertEqual(calls[1], ("CreateCircleByRadius", (0.01, 0.02, 0.0, 0.015)))
        # polygon 3 cạnh khép kín
        self.assertEqual(len([c for c in calls if c[0] == "CreateLine"]), 3)
        self.assertTrue(all(self.doc.SketchManager.add_to_db_during_draw))
        self.assertFalse(self.doc.SketchManager.AddToDB)

    def test_02_extrude_100x50x10_exact_volume_and_directions(self):
        # 100 x 50 x 10 mm = 50_000 mm3 = 5e-5 m3
        server.sw_sketch("front", [{"type": "rectangle", "x1": 0, "y1": 0, "x2": 100, "y2": 50}])
        out = server.sw_extrude("Sketch1", depth=10, direction="positive")
        self.assertAlmostEqual(self.doc.volume_m3, 5e-5, places=12)
        self.assertEqual(out["volume_mm3"], 50000.0)
        self.assertEqual(out["box_mm"], {"min": [0.0, 0.0, 0.0], "max": [100.0, 50.0, 10.0]})

        # Thử negative, symmetric, start_offset trên doc mới
        for direction, offset, expected_min, expected_max in (
            ("negative", 0, [0.0, 0.0, -10.0], [100.0, 50.0, 0.0]),
            ("symmetric", 0, [0.0, 0.0, -5.0], [100.0, 50.0, 5.0]),
            ("positive", 20, [0.0, 0.0, 20.0], [100.0, 50.0, 30.0]),
        ):
            doc = FakeDoc()
            self.app.ActiveDoc = doc
            server.sw_sketch("front", [{"type": "rectangle", "x1": 0, "y1": 0, "x2": 100, "y2": 50}])
            r = server.sw_extrude("Sketch1", 10, direction=direction, start_offset=offset)
            self.assertEqual(r["volume_mm3"], 50000.0)
            self.assertEqual(r["box_mm"], {"min": expected_min, "max": expected_max})

    def test_03_revolve_degrees_to_radians(self):
        server.sw_sketch("front", [
            {"type": "rectangle", "x1": 10, "y1": 0, "x2": 20, "y2": 30},
            {"type": "centerline", "x1": 0, "y1": 0, "x2": 0, "y2": 40},
        ])
        server.sw_revolve("Sketch1", angle=90)
        last = self.doc.FeatureManager.last_calls[-1][1]
        # 90 độ = pi/2 rad
        self.assertAlmostEqual(last["angle_rad"], math.pi / 2, places=9)
        with self.assertRaises(ValueError):
            server.sw_revolve("Sketch1", angle=0)
        with self.assertRaises(ValueError):
            server.sw_revolve("Sketch1", angle=361)

    def test_04_chamfer_mm_to_m_and_deg_to_rad(self):
        server.sw_sketch("front", [{"type": "rectangle", "x1": 0, "y1": 0, "x2": 100, "y2": 50}])
        server.sw_extrude("Sketch1", 10)
        server.sw_chamfer([[0, 0, 5]], distance=5, angle=30)
        last = self.doc.FeatureManager.last_calls[-1][1]
        self.assertAlmostEqual(last["distance_m"], 0.005)
        self.assertAlmostEqual(last["angle_rad"], math.radians(30), places=9)

    def test_05_cut_dir1_misses_deletes_then_tries_dir2(self):
        # Khối gốc nằm phía -Z: z in [-10, 0], thể tích = 100*50*10 = 50000 mm3
        server.sw_sketch("front", [{"type": "rectangle", "x1": 0, "y1": 0, "x2": 100, "y2": 50}])
        server.sw_extrude("Sketch1", 10, direction="negative")
        # Ô cắt 20 x 20 mm, sâu 10 mm -> thể tích cắt = 4000 mm3; còn lại = 46000 mm3
        server.sw_sketch("front", [{"type": "rectangle", "x1": 20, "y1": 10, "x2": 40, "y2": 30}])
        res = server.sw_cut("Sketch2", depth=10)
        self.assertEqual(res["volume_mm3"], 46000.0)
        # Hướng 1 (reverse=False) không cắt trúng -> đã xóa Cut-Extrude1
        self.assertEqual(self.doc.Extension.delete_calls, 1)
        self.assertEqual(self.doc.deleted_names, ["Cut-Extrude1"])
        self.assertEqual(res["feature"], "Cut-Extrude2")
        cut_calls = [c[1]["reverse"] for c in self.doc.FeatureManager.last_calls if c[0] == "FeatureCut4"]
        self.assertEqual(cut_calls, [False, True])

    def test_06_cut_both_directions_fail_deletes_both(self):
        server.sw_sketch("front", [{"type": "rectangle", "x1": 0, "y1": 0, "x2": 100, "y2": 50}])
        server.sw_extrude("Sketch1", 10, direction="negative")
        server.sw_sketch("front", [{"type": "rectangle", "x1": 200, "y1": 0, "x2": 220, "y2": 20}])
        with self.assertRaises(sw_com.SwError):
            server.sw_cut("Sketch2", depth=10)
        self.assertEqual(self.doc.Extension.delete_calls, 2)
        self.assertEqual(self.doc.deleted_names, ["Cut-Extrude1", "Cut-Extrude2"])
        self.assertAlmostEqual(self.doc.volume_m3, 5e-5, places=12)

    def test_07_broken_feature_deleted_warning_kept(self):
        server.sw_sketch("front", [{"type": "rectangle", "x1": 0, "y1": 0, "x2": 100, "y2": 50}])
        # Mã lỗi 1, warn=False -> phải xóa feature dù thể tích tăng
        self.doc.next_error_code = 1
        self.doc.next_is_warning = False
        with self.assertRaises(sw_com.SwError):
            server.sw_extrude("Sketch1", 10)
        self.assertEqual(self.doc.Extension.delete_calls, 1)
        self.assertEqual(self.doc.volume_m3, 0.0)

        # Mã lỗi 1, warn=True (chỉ cảnh báo) -> giữ feature
        self.doc.next_is_warning = True
        res = server.sw_extrude("Sketch1", 10)
        self.assertEqual(res["volume_mm3"], 50000.0)
        self.assertEqual(self.doc.Extension.delete_calls, 1)

    def test_08_set_dimension_units_and_rollback_on_error(self):
        dim_len = FakeDimension("D1@Boss-Extrude1@Part1.SLDPRT", 0, 0.01)  # 10 mm
        dim_ang = FakeDimension("D2@Sketch1@Part1.SLDPRT", 1, math.pi / 6)  # 30 deg
        self.doc.params = {"D1@Boss-Extrude1": dim_len, "D2@Sketch1": dim_ang}

        r1 = server.sw_set_dimension("D1@Boss-Extrude1", 25)
        self.assertEqual(r1["old"], 10.0)
        self.assertEqual(r1["new"], 25)
        self.assertAlmostEqual(dim_len.get("SystemValue"), 0.025)

        r2 = server.sw_set_dimension("D2@Sketch1", 45)
        self.assertEqual(r2["old"], 30.0)
        self.assertAlmostEqual(dim_ang.get("SystemValue"), math.pi / 4, places=9)

        # Lỗi EditRebuild3 -> trả lại 0.025 m và gọi EditRebuild3 lần 2
        self.doc.rebuild_ok = False
        self.doc.rebuild_calls = 0
        with self.assertRaises(sw_com.SwError):
            server.sw_set_dimension("D1@Boss-Extrude1", 999)
        self.assertAlmostEqual(dim_len.get("SystemValue"), 0.025)
        self.assertEqual(self.doc.rebuild_calls, 2)

        # EditRebuild3 = True nhưng SolidWorks không nhận giá trị mới -> trả lại giá trị cũ
        self.doc.rebuild_ok = True
        dim_len.accept_change = False
        with self.assertRaises(sw_com.SwError):
            server.sw_set_dimension("D1@Boss-Extrude1", 80)
        self.assertAlmostEqual(dim_len.get("SystemValue"), 0.025)

    def test_09_mass_properties_and_density_warning(self):
        server.sw_sketch("front", [{"type": "rectangle", "x1": 0, "y1": 0, "x2": 100, "y2": 50}])
        server.sw_extrude("Sketch1", 10)
        # Mặc định 1000 kg/m3 -> 5e-5 * 1000 = 0.05 kg, có warning
        m1 = server.sw_mass_properties()
        self.assertEqual(m1["mass_kg"], 0.05)
        self.assertIn("warning", m1)

        # Plain Carbon Steel 7850 kg/m3 -> 5e-5 * 7850 = 0.3925 kg
        m2 = server.sw_set_material("Plain Carbon Steel")
        self.assertEqual(m2["mass_kg"], 0.3925)
        self.assertEqual(m2["density_kg_m3"], 7850.0)
        self.assertNotIn("warning", m2)

    def test_10_bom_skips_suppressed_and_children_groups_qty(self):
        self.doc.kind = server.ASSEMBLY
        self.doc.components = [
            FakeComponent("Bolt-1", r"C:\Lib\bolt.sldprt", "M8"),
            FakeComponent("Bolt-2", r"C:\Lib\BOLT.SLDPRT", "M8"),
            FakeComponent("Bolt-3", r"C:\Lib\bolt.sldprt", "M10"),
            FakeComponent("Bracket-1", r"C:\Lib\bracket.sldprt", "Default", suppressed=True),
            FakeComponent("Sub-1", r"C:\Lib\sub.sldasm", "Default", suppressed=True),
            FakeComponent("Sub-1/Pin-1", r"C:\Lib\pin.sldprt", "Default", suppressed=False),
            FakeComponent("Sub-2", r"C:\Lib\sub2.sldasm", "Default"),
            FakeComponent("Sub-2/Pin-2", r"C:\Lib\pin.sldprt", "Default"),
            FakeComponent("Sub-2/Washer-1", r"C:\Lib\washer.sldprt", "Default", exclude=True),
            FakeComponent("Sub-2/SubSub-1", r"C:\Lib\subsub.sldasm", "Default", suppressed=True),
            FakeComponent("Sub-2/SubSub-1/Nut-1", r"C:\Lib\nut.sldprt", "Default"),
        ]
        bom = server.sw_bom()
        summary = {(r["part"].lower(), r["configuration"]): r["quantity"] for r in bom["rows"]}
        self.assertEqual(summary, {("bolt", "M8"): 2, ("bolt", "M10"): 1, ("pin", "Default"): 1})
        self.assertEqual(
            bom["skipped"],
            ["Bracket-1", "Sub-1", "Sub-2/SubSub-1", "Sub-2/Washer-1"],
        )

    def test_11_save_new_and_export_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            existing_prt = Path(d) / "a.sldprt"
            existing_prt.write_bytes(b"OLD")
            with self.assertRaises(sw_com.SwError):
                server.sw_save_new(str(existing_prt))

            existing_step = Path(d) / "a.step"
            existing_step.write_bytes(b"OLD")
            with self.assertRaises(sw_com.SwError):
                server.sw_export(str(existing_step))

            new_prt = Path(d) / "b.sldprt"
            out = server.sw_save_new(str(new_prt))
            self.assertTrue(new_prt.is_file())
            self.assertEqual(out["bytes"], len(b"FAKE-SW"))

            new_stl = Path(d) / "b.stl"
            exp = server.sw_export(str(new_stl))
            self.assertIn("note", exp)

            # Drawing không cho xuất .step
            self.doc.kind = server.DRAWING
            with self.assertRaises(ValueError):
                server.sw_export(str(Path(d) / "c.step"))

    def test_12_delete_feature_requires_confirmed(self):
        server.sw_sketch("front", [{"type": "rectangle", "x1": 0, "y1": 0, "x2": 100, "y2": 50}])
        with self.assertRaises(sw_com.SwError):
            server.sw_delete_feature("Sketch1", confirmed=False)
        self.assertEqual(self.doc.Extension.delete_calls, 0)
        self.assertIn("Sketch1", [f.Name for f in self.doc.features])

        server.sw_delete_feature("Sketch1", confirmed=True)
        self.assertEqual(self.doc.Extension.delete_calls, 1)
        self.assertNotIn("Sketch1", [f.Name for f in self.doc.features])

    def test_14_list_dimensions_dedup_and_run_python_confirmed(self):
        d1 = FakeDimension("D1@Boss-Extrude1@Part1.SLDPRT", 0, 0.05)  # 50 mm
        d2 = FakeDimension("D2@Boss-Extrude1@Part1.SLDPRT", 1, math.pi / 2)  # 90 deg
        f = FakeFeature(self.doc, "Boss-Extrude1", "Extrusion", display_dims=[FakeDisplayDim(d1), FakeDisplayDim(d1), FakeDisplayDim(d2)])
        self.doc.features.append(f)
        dims = server.sw_list_dimensions()
        self.assertEqual(dims, [
            {"name": "D1@Boss-Extrude1", "value": 50.0, "unit": "mm"},
            {"name": "D2@Boss-Extrude1", "value": 90.0, "unit": "deg"},
        ])

        with self.assertRaises(sw_com.SwError):
            server.sw_run_python("print(1)")
        out = server.sw_run_python("print(doc.call('GetTitle'))", confirmed=True)
        self.assertEqual(out.strip(), "Part1.SLDPRT")

    def test_15_fake_com_strict_and_sw_com_helpers(self):
        with self.assertRaises(AttributeError):
            self.doc.get("KhongTonTai")
        with self.assertRaises(AttributeError):
            self.doc.call("HamKhongTonTai")
        with self.assertRaises(AttributeError):
            self.doc.put("ThuocTinhKhongTonTai", 1)

        # Kiểm tra out_* VARIANT và _explain của sw_com
        vl, vb, vt = sw_com.out_long(), sw_com.out_bool(), sw_com.out_text()
        self.assertEqual((vl.value, vb.value, vt.value), (0, False, ""))

        class DummyErr:
            hresult = sw_com.E_BUSY[0]
            excepinfo = None
            strerror = ""

        self.assertIn("bận", sw_com._explain(DummyErr(), "OpenDoc6"))


if __name__ == "__main__":
    unittest.main()
