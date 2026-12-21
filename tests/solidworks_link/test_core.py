import importlib.util
from pathlib import Path
import tempfile
import unittest

path = Path(__file__).resolve().parents[2] / "src/solidworks_link/core.py"
spec = importlib.util.spec_from_file_location("swl_core", path)
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)

class CoreTests(unittest.TestCase):
    def test_quality(self):
        self.assertGreater(core.tolerance(16, .05), core.tolerance(64, .05))
        with self.assertRaises(ValueError):
            core.tolerance(0, .05)

    def test_fingerprint(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "a.sldprt"
            p.write_bytes(b"one")
            first = core.fingerprint(p)
            p.write_bytes(b"two")
            self.assertNotEqual(first, core.fingerprint(p))

    def test_ambiguous(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for sub in ("a", "b"):
                (root / sub).mkdir()
                (root / sub / "same.sldprt").touch()
            with self.assertRaises(ValueError):
                core.resolve_part("same.sldprt", root)

    def test_change(self):
        old = {"a": ([0, 0, 0], [1, 1, 1], 6)}
        self.assertFalse(core.changed_significantly(old, old))
        self.assertTrue(core.changed_significantly(old, {}))
        self.assertTrue(core.changed_significantly(old, {"a": ([0,0,0],[3,1,1],6)}))

if __name__ == "__main__":
    unittest.main()
