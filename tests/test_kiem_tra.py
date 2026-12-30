"""Kiểm tra chính công cụ tự kiểm tra (kiem_tra.py): SOLIDWORKS chạy đúng thì báo đạt, hỏng thì phải báo hỏng."""
import contextlib
import io
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import kiem_tra  # noqa: E402
import server  # noqa: E402


class FakeSolidWorks:
    """Mô phỏng ở mức công cụ sw_*: khối hộp có lỗ, bo, vát, tính thể tích bằng công thức riêng."""

    def __init__(self):
        self.docs, self.closed, self.props, self.n = [{"title": "Khach.SLDPRT", "kind": "part"}], [], {}, 0
        self.h, self.area, self.comps, self.pos = 0, 0, 0, {}
        self.shape = None

    def sw_ping(self):
        return {"solidworks": "32.1.0", "documents": list(self.docs)}

    def sw_new_document(self, kind, paper="A3"):
        self.n += 1
        self.docs.append({"title": f"Moi{self.n}", "kind": kind})

    def sw_sketch(self, plane, shapes):
        self.shape = shapes[0]
        return {"sketch": "Sketch"}

    def state(self):
        return {"feature": "Đùn1", "volume_mm3": self.area * self.h, "box_mm": {"min": [0, 0, 0], "max": [100, 50, self.h]}}

    def sw_extrude(self, sketch, depth):
        self.h, self.area = depth, 5000
        return self.state()

    def sw_cut(self, sketch):
        self.area -= math.pi * self.shape["d"] ** 2 / 4
        return self.state()

    def sw_list_edges(self):
        lines = [{"kind": "line", "start": [x, y, 0], "end": [x, y, self.h], "pick": [x, y, self.h / 2]} for x in (0, 100) for y in (0, 50)]
        return lines + [{"kind": "circle", "radius": 5.0, "pick": [55, 25, z]} for z in (0, self.h)]

    def sw_fillet(self, picks, r):
        assert picks == [[0, 0, 10]]
        self.area -= r * r - math.pi * r * r / 4
        return self.state()

    def sw_chamfer(self, picks, d):
        assert picks == [[100, 50, 10]]
        self.area -= d * d / 2
        return self.state()

    def sw_list_dimensions(self):
        return [{"name": "D1@Sketch", "value": 20.0}, {"name": "D1@Đùn1", "value": 20.0}]

    def sw_set_dimension(self, name, value):
        assert name == "D1@Đùn1"
        self.h = value
        return self.state()

    def sw_set_material(self, name):
        v = self.area * self.h
        return {"mass_kg": round(v * 7.8e-6, 6), "volume_mm3": v, "density_kg_m3": 7800.0}

    def sw_set_property(self, k, v):
        self.props[k] = v

    def sw_get_properties(self):
        return self.props

    def sw_save_new(self, path):
        if Path(path).exists():
            raise server.SwError("File đã có")
        Path(path).write_bytes(b"x")

    def sw_export(self, path):
        Path(path).write_bytes(b"x")

    def sw_screenshot(self):
        return mock.Mock(data=b"\x89PNG....")

    def sw_add_component(self, path, x=0, y=0, z=0):
        self.comps += 1
        self.pos[f"thu-{self.comps}"] = [x, y, z]
        return {"component": f"thu-{self.comps}"}

    def sw_bom(self):
        return {"rows": [{"part": "thu", "quantity": self.comps}]}

    def sw_mate_planes(self, a, pa, b, pb, mate="coincident", distance=0):
        if mate == "distance":
            self.pos[a][0] = self.pos[b][0] - distance
        return {"components": [{"name": k, "origin_mm": v} for k, v in self.pos.items()]}

    def sw_add_standard_views(self, path):
        return {"views": [1, 2, 3]}

    def sw_drawing_scale(self, a, b):
        pass

    def connect(self):
        return self

    def call(self, name, title):
        assert name == "CloseDoc"
        self.closed.append(title)
        self.docs = [d for d in self.docs if d["title"] != title]


class T(unittest.TestCase):
    def run_check(self, fake):
        names = [n for n in dir(FakeSolidWorks) if n.startswith("sw_")] + ["connect"]
        with contextlib.ExitStack() as st, tempfile.TemporaryDirectory() as d:
            for n in names:
                st.enter_context(mock.patch.object(server, n, getattr(fake, n)))
            st.enter_context(mock.patch.object(kiem_tra, "__file__", str(Path(d) / "kiem_tra.py")))
            out = io.StringIO()
            out.reconfigure = lambda **k: None
            st.enter_context(contextlib.redirect_stdout(out))
            code = kiem_tra.main()
            report = next((Path(d) / "ket-qua").glob("*.txt"), None) if (Path(d) / "ket-qua").is_dir() else None
            return code, out.getvalue(), report.read_text(encoding="utf-8-sig") if report else ""

    def test_all_pass_and_user_file_untouched(self):
        fake = FakeSolidWorks()
        code, out, report = self.run_check(fake)
        self.assertEqual((code, "CHUA DAT" in out), (0, False), out)
        self.assertIn("16/16 buoc dat", report)
        self.assertEqual([d["title"] for d in fake.docs], ["Khach.SLDPRT"])
        self.assertEqual(fake.closed, ["Moi3", "Moi2", "Moi1"])  # bản vẽ, lắp ráp, rồi chi tiết

    def test_broken_fillet_is_reported_and_rest_continues(self):
        fake = FakeSolidWorks()

        def broken(picks, r):
            raise server.SwError("không tạo được góc bo")
        fake.sw_fillet = broken
        code, out, report = self.run_check(fake)
        self.assertEqual(code, 1)
        self.assertIn("CHUA DAT | Bo canh R5", report)
        self.assertIn("15/16 buoc dat", report)

    def test_wrong_volume_is_caught(self):
        fake = FakeSolidWorks()
        real = fake.sw_extrude
        fake.sw_extrude = lambda s, d: {**real(s, d), "volume_mm3": 100100}  # lệch 0,1 %
        code, _, report = self.run_check(fake)
        self.assertEqual(code, 1)
        self.assertIn("do duoc 100100.000, dung ra phai la 100000.000", report)
        self.assertIn("BO QUA | Cat lo phi 10 xuyen", report)
        self.assertEqual([d["title"] for d in fake.docs], ["Khach.SLDPRT"])

    def test_not_running(self):
        fake = FakeSolidWorks()

        def closed():
            raise server.SwError("chưa mở")
        fake.sw_ping = closed
        code, out, report = self.run_check(fake)
        self.assertEqual((code, report), (1, ""))
        self.assertIn("CHUA CHAY DUOC", out)


if __name__ == "__main__":
    unittest.main()
