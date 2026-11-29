"""Tests for TeX distribution selection and probing (no TeX needed).

Run: python tests/test_texdist.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from btx import texdist  # noqa: E402
import build  # noqa: E402


def fake_bin(base: Path, *parts) -> Path:
    d = base.joinpath(*parts)
    d.mkdir(parents=True)
    for t in ("lualatex", "latexmk"):
        (d / (t + texdist.EXE)).write_text("", encoding="utf-8")
    return d


class FakePopen:
    """Stands in for subprocess.Popen in the probe."""
    mode = "ok"
    calls = 0

    def __init__(self, cmd, cwd=None, **kw):
        FakePopen.calls += 1
        self.cwd = cwd
        self.returncode = 0
        self.pid = 1

    def communicate(self, timeout=None):
        if FakePopen.mode == "timeout" and timeout == texdist.PROBE_TIMEOUT:
            raise subprocess.TimeoutExpired("lualatex", timeout)
        if FakePopen.mode == "ok":
            (Path(self.cwd) / "p.pdf").write_bytes(b"%PDF")
        else:
            self.returncode = 1
        return b"", b""


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.old = os.environ.get("BTX_TEXBIN")
        os.environ.pop("BTX_TEXBIN", None)

    def tearDown(self):
        os.environ.pop("BTX_TEXBIN", None)
        if self.old is not None:
            os.environ["BTX_TEXBIN"] = self.old

    def test_env_dir_without_tools_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["BTX_TEXBIN"] = d
            with self.assertRaises(ValueError):
                texdist.find_texbin()

    def test_env_dir_with_tools_wins_and_is_resolved(self):
        with tempfile.TemporaryDirectory() as d:
            b = fake_bin(Path(d), "x")
            os.environ["BTX_TEXBIN"] = str(b)
            found, src = texdist.find_texbin()
            self.assertEqual((found, src), (b.resolve(), "env"))
            self.assertTrue(texdist.tool_env(found)["PATH"].startswith(str(b.resolve())))

    def test_relative_env_dir_resolved_against_cwd(self):
        with tempfile.TemporaryDirectory() as d:
            fake_bin(Path(d), "rel")
            old = os.getcwd()
            os.chdir(d)
            try:
                os.environ["BTX_TEXBIN"] = "rel"
                self.assertEqual(texdist.find_texbin()[0], (Path(d) / "rel").resolve())
            finally:
                os.chdir(old)

    def test_candidates_newest_year_first_and_junk_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "texlive"
            old = fake_bin(root, "2024", "bin", "windows")
            new = fake_bin(root, "2026", "bin", "windows")
            mid = fake_bin(root, "2025", "bin", "x86_64-linux")
            fake_bin(root, "20x6", "bin", "windows")       # not a 4-digit year
            fake_bin(root, "2099x", "bin", "windows")      # not a 4-digit year
            (root / "2027" / "bin" / "empty").mkdir(parents=True)  # no tools
            self.assertEqual(texdist._candidates([root, Path(d) / "missing"]), [new, mid, old])

    def test_candidates_survive_oserror(self):
        bad = mock.Mock()
        bad.is_dir.side_effect = PermissionError("denied")
        self.assertEqual(texdist._candidates([bad]), [])

    def test_auto_detection_beats_path(self):
        with tempfile.TemporaryDirectory() as d:
            b = fake_bin(Path(d) / "texlive", "2026", "bin", "windows")
            with mock.patch.object(texdist, "default_roots", return_value=[Path(d) / "texlive"]):
                self.assertEqual(texdist.find_texbin(), (b, "auto"))


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.lua = self.dir / "lualatex"
        self.lua.write_text("", encoding="utf-8")
        self.cache = self.dir / ".btx-probe"
        FakePopen.calls = 0
        FakePopen.mode = "ok"
        self.patches = [
            mock.patch.object(texdist, "which", return_value=str(self.lua)),
            mock.patch.object(texdist, "_kpse", return_value=None),
            mock.patch.object(texdist.subprocess, "Popen", FakePopen),
            mock.patch.object(texdist, "kill_tree", return_value=None),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def probe(self, mode="accessible"):
        return texdist.probe_documentmetadata(None, mode, self.cache)

    def test_miss_then_hit(self):
        self.assertTrue(self.probe())
        self.assertEqual(FakePopen.calls, 1)
        self.assertTrue(self.probe())
        self.assertEqual(FakePopen.calls, 1)  # served from the cache
        self.assertEqual(list(json.loads(self.cache.read_text(encoding="utf-8")).values()), [True])

    def test_definite_failure_is_cached(self):
        FakePopen.mode = "fail"
        self.assertFalse(self.probe())
        self.assertFalse(self.probe())
        self.assertEqual(FakePopen.calls, 1)

    def test_timeout_is_not_cached(self):
        FakePopen.mode = "timeout"
        self.assertFalse(self.probe())
        self.assertFalse(self.cache.exists())
        FakePopen.mode = "ok"
        self.assertTrue(self.probe())  # re-probed, not poisoned by the timeout

    def test_oserror_is_not_cached(self):
        with mock.patch.object(texdist.subprocess, "Popen", side_effect=OSError("boom")):
            self.assertFalse(self.probe())
        self.assertFalse(self.cache.exists())

    def test_corrupt_or_wrong_type_cache_is_reset(self):
        for junk in ("{not json", "[1, 2]", '"str"'):
            self.cache.write_text(junk, encoding="utf-8")
            FakePopen.calls = 0
            self.assertTrue(self.probe())
            self.assertEqual(FakePopen.calls, 1, junk)
            self.assertIsInstance(json.loads(self.cache.read_text(encoding="utf-8")), dict)

    def test_key_changes_with_format_mtime(self):
        self.assertTrue(self.probe())
        fmt = self.dir / "lualatex.fmt"
        fmt.write_text("x", encoding="utf-8")
        with mock.patch.object(texdist, "_kpse", side_effect=lambda tb, *a: str(fmt) if "-format=fmt" in a else None):
            self.assertTrue(self.probe())
        self.assertEqual(FakePopen.calls, 2)  # a different format file means a new probe

    def test_unknown_mode_is_false(self):
        self.assertFalse(self.probe("none"))


class BuildHelperTests(unittest.TestCase):
    def tearDown(self):
        os.environ.pop("BTX_TIMEOUT", None)
        os.environ.pop("BTX_OPENIN", None)

    def test_path_join_has_single_trailing_separator(self):
        self.assertEqual(build._join_paths("/x//", ""), "/x//" + os.pathsep)
        self.assertEqual(build._join_paths("/x//", "/a" + os.pathsep + os.pathsep), "/x//" + os.pathsep + "/a" + os.pathsep)

    def test_bad_timeout_is_clear_error(self):
        os.environ["BTX_TIMEOUT"] = "abc"
        with self.assertRaises(build.BuildError):
            build.get_timeout()

    def test_openin_only_p_or_r(self):
        self.assertEqual(build.get_openin(), "p")
        os.environ["BTX_OPENIN"] = "r"
        self.assertEqual(build.get_openin(), "r")
        os.environ["BTX_OPENIN"] = "a"
        with self.assertRaises(build.BuildError):
            build.get_openin()


if __name__ == "__main__":
    unittest.main(verbosity=1)
