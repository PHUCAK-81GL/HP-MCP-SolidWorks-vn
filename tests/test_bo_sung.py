"""Bài kiểm tra bổ sung bằng đối tượng giả: các công cụ còn lại và các lỗi đã từng gặp."""
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import server  # noqa: E402


class Fake:
    """Đối tượng giả: chỉ có đúng các mục được khai báo, gọi mục khác là báo lỗi. Ghi lại mọi lần put, call."""

    def __init__(self, **members):
        self.m, self.log = members, []

    def _use(self, name, args):
        v = self.m[name]
        return v(*args) if callable(v) else v

    def get(self, name, *args):
        return self._use(name, args)

    def call(self, name, *args):
        self.log.append((name, *args))
        return self._use(name, args)

    def put(self, name, value):
        if name not in self.m:
            raise KeyError(name)
        self.log.append(("put", name, value))
        self.m[name] = value

    def has(self, name):
        return name in self.m

    def item(self, i):
        return self.m["_items"][i]

    def items(self):
        return iter(self.m["_items"])


def col(*items, **more):
    return Fake(_items=list(items), Count=len(items), **more)


from sw_com import EMPTY, SwError  # noqa: E402


def feature(name, kind="ProfileFeature", **more):
    return Fake(Name=name, GetTypeName2=kind, Select2=True, GetNextFeature=None, **more)


def chain(*fs):
    for a, b in zip(fs, fs[1:]):
        a.m["GetNextFeature"] = b
    return fs[0]


def planes(prefix):
    # Tên mặt phẳng tiếng Việt: chương trình phải nhận theo thứ tự, không theo tên.
    return [feature(f"{prefix}{n}", "RefPlane") for n in ("Trước", "Trên", "Phải")]


class T(unittest.TestCase):
    def use(self, doc=None, **app):
        self.app = Fake(ActiveDoc=doc, **app)
        p = mock.patch.object(server, "connect", lambda: self.app)
        p.start()
        self.addCleanup(p.stop)

    def test_ping(self):
        d = Fake(GetTitle="A.SLDPRT", GetType=1)
        self.use(d, RevisionNumber="32.1.0", GetDocuments=(d,))
        self.assertEqual(server.sw_ping()["documents"], [{"title": "A.SLDPRT", "kind": "part"}])
        self.use(None, RevisionNumber="32.1.0", GetDocuments=None)
        self.assertEqual(server.sw_ping()["documents"], [])

    def test_new_document_template_and_paper(self):
        with tempfile.NamedTemporaryFile(suffix=".drwdot") as f:
            asked = []
            self.use(None, GetUserPreferenceStringValue=lambda n: asked.append(n) or f.name,
                     NewDocument=lambda *a: Fake(GetTitle="Draw1"))
            server.sw_new_document("drawing", "A3")
            self.assertEqual(asked, [10])
            self.assertEqual(self.app.log[-1], ("NewDocument", f.name, 8, 0.0, 0.0))
        self.use(None, GetUserPreferenceStringValue="")
        with self.assertRaisesRegex(SwError, "template"):
            server.sw_new_document("part")

    def test_open(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.sldasm"
            p.write_bytes(b"x")
            self.use(None, OpenDoc6=lambda *a: Fake(GetTitle="a"), ActivateDoc3=None)
            server.sw_open(str(p), read_only=True)
            self.assertEqual(self.app.log[0][1:5], (str(p), 2, 3, ""))
            with self.assertRaises(ValueError):
                server.sw_open(str(p.with_suffix(".txt")))

    def edge(self, curve, u0, u1, at, a=None, b=None):
        return Fake(GetCurve=curve, GetStartVertex=a, GetEndVertex=b, GetCurveParams3=Fake(UMinValue=u0, UMaxValue=u1), Evaluate=at)

    def test_edges_pick_is_middle_of_edge(self):
        # Đường tròn R15 tâm (10,20,30), trục Z. Tham số u là góc, điểm giữa của 0..2pi là góc pi: x = 10 - 15 = -5.
        def at(u):
            return (0.01 + 0.015 * math.cos(u), 0.02 + 0.015 * math.sin(u), 0.03, 0, 0, 0, 1)
        circle = Fake(IsCircle=True, CircleParams=(0.01, 0.02, 0.03, 0, 0, 1, 0.015))
        p, q = Fake(GetPoint=at(0)[:3]), Fake(GetPoint=at(math.pi / 2)[:3])
        line = Fake(IsCircle=False, IsLine=True)
        v, w = Fake(GetPoint=(0, 0, 0)), Fake(GetPoint=(0.1, 0, 0))
        body = Fake(GetEdges=(self.edge(circle, 0, 2 * math.pi, at), self.edge(circle, 0, math.pi / 2, at, p, q),
                              self.edge(line, 0, 0.1, lambda u: (u, 0, 0, 1, 0, 0, 1), v, w)))
        self.use(Fake(GetType=1, GetBodies2=(body,)))
        c, a, ln = server.sw_list_edges()
        self.assertEqual((c["kind"], c["pick"]), ("circle", [-5, 20, 30]))
        # Cung 90 độ: điểm giữa ở 45 độ = (10 + 10.6066, 20 + 10.6066), KHÔNG trùng đỉnh đầu cung.
        self.assertEqual((a["kind"], a["pick"]), ("arc", [20.6066, 30.6066, 30]))
        self.assertNotEqual(a["pick"], a["start"])
        self.assertEqual((ln["kind"], ln["pick"]), ("line", [50, 0, 0]))

    def test_fillet_arguments(self):
        vol = [1e-4]
        fm = Fake(FeatureFillet3=lambda *a: vol.__setitem__(0, 9.9e-5) or feature("Fillet1", GetErrorCode2=0))
        ext = Fake(SelectByID2=True, GetMassProperties2=lambda *a: (0, 0, 0, vol[0], 0, 0))
        self.use(Fake(GetType=1, Extension=ext, FeatureManager=fm, ClearSelection2=None, GetPartBox=None))
        out = server.sw_fillet([[1, 2, 3], [4, 5, 6]], 5)
        self.assertEqual(out["volume_mm3"], 99000)
        self.assertEqual(fm.log[0][1:3], (195, 0.005))
        self.assertEqual(fm.log[0][8:], (EMPTY,) * 7)
        picks = [c for c in ext.log if c[0] == "SelectByID2"]
        self.assertEqual([(c[3:6], c[6]) for c in picks], [((0.001, 0.002, 0.003), False), ((0.004, 0.005, 0.006), True)])

    def test_properties(self):
        data = {"Description": "Trụ"}
        pm = Fake(GetNames=lambda: tuple(data), Get=lambda n: data.get(n, ""), Add3=lambda n, t, v, o: data.__setitem__(n, v) or 0)
        ext = Fake(CustomPropertyManager=lambda config: pm)
        self.use(Fake(GetType=1, Extension=ext))
        self.assertEqual(server.sw_get_properties(), {"Description": "Trụ"})
        self.assertEqual(server.sw_set_property("PartNo", "T-01"), {"name": "PartNo", "old": None, "new": "T-01"})
        pm.m["Add3"] = 0  # SOLIDWORKS không ghi: phải báo lỗi
        with self.assertRaises(SwError):
            server.sw_set_property("PartNo", "T-02")

    def comp(self, name, ps):
        return Fake(Name2=name, GetPathName="C:\\x.sldprt", ReferencedConfiguration="Default", IsSuppressed=False, IsFixed=False,
                    FirstFeature=chain(*ps), Transform2=Fake(ArrayData=[1, 0, 0, 0, 1, 0, 0, 0, 1, 0.1, 0.2, 0.3, 1]))

    def test_mate_planes(self):
        pa, pb, own = planes("A"), planes("B"), planes("Cụm")
        a, b = self.comp("a-1", pa), self.comp("b-1", pb)
        doc = Fake(GetType=2, GetComponents=(a, b), ClearSelection2=None, AddMate5=lambda *x: Fake(), EditRebuild3=True, FirstFeature=chain(*own))
        self.use(doc)
        out = server.sw_mate_planes("a-1", "top", "b-1", "right", "distance", 50, "aligned")
        self.assertEqual((pa[1].log[-1], pb[2].log[-1]), (("Select2", False, 1), ("Select2", True, 1)))
        mate = next(c for c in doc.log if c[0] == "AddMate5")
        self.assertEqual(mate[1:7], (5, 0, False, 0.05, 0.05, 0.05))
        self.assertEqual(len(mate), 16)
        self.assertEqual(out["components"][0]["origin_mm"], [100, 200, 300])
        server.sw_mate_planes("a-1", "front", "", "front")
        self.assertEqual(own[0].log[-1], ("Select2", True, 1))
        doc.m["AddMate5"] = None
        with self.assertRaises(SwError):
            server.sw_mate_planes("a-1", "front", "b-1", "front")
        with self.assertRaisesRegex(SwError, "a-1, b-1"):
            server.sw_mate_planes("c-1", "front", "b-1", "front")

    def test_add_component_returns_to_assembly(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "tru.sldprt"
            p.write_bytes(b"x")
            doc = Fake(GetType=2, GetTitle="Cum1", AddComponent5=lambda *a: Fake(Name2="tru-1", IsFixed=True))
            self.use(doc, OpenDoc6=Fake(), ActivateDoc3=None)
            self.assertEqual(server.sw_add_component(str(p), 10, 20, 30), {"component": "tru-1", "fixed": True})
            self.assertEqual([c[0] for c in self.app.log], ["OpenDoc6", "ActivateDoc3"])
            self.assertEqual(self.app.log[1][1], "Cum1")
            self.assertEqual(doc.log[-1][6:], (0.01, 0.02, 0.03))

    def test_drawing(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "tru.sldprt"
            p.write_bytes(b"x")
            sheet = Fake(GetViews=(Fake(GetName2="V1", ScaleDecimal=0.2),), SetScale=True)
            doc = Fake(GetType=3, Create1stAngleViews2=True, GetCurrentSheet=sheet, EditRebuild3=True)
            self.use(doc)
            self.assertEqual(server.sw_add_standard_views(str(p))["views"], [{"name": "V1", "scale": 0.2}])
            self.assertEqual(server.sw_drawing_scale(1, 5)["scale"], "1:5")
            self.assertEqual(sheet.log[-2][1:3], (1, 5))

    def test_screenshot_and_wrong_kind(self):
        def save(path, *a):
            Path(path).write_bytes(b"PNG")
            return True
        doc = Fake(GetType=1, Extension=Fake(SaveAs=save), ClearSelection2=None, FirstFeature=chain(feature("Sketch1")))
        self.use(doc)
        self.assertEqual(server.sw_screenshot().data, b"PNG")
        self.assertEqual(server.sw_list_features(), [{"name": "Sketch1", "type": "ProfileFeature"}])
        with self.assertRaisesRegex(SwError, "assembly"):
            server.sw_bom()


if __name__ == "__main__":
    unittest.main()
