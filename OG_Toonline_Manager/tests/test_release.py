# -*- coding: utf-8 -*-
"""リリースのしかた（版・変更点・開発用の部分・リリースのフォルダ）と、パッケージの読み込みの確認。

    cd OG_Toonline_Manager/tests
    py -3 -m unittest discover -s . -p "test_*.py"          （Maya が要るものはスキップ）
    mayapy -m unittest discover -s . -p "test_*.py"         （全部）

このフォルダがあることが「開発版」の印にもなる（リリースには入れない）。
"""
import ast
import io
import os
import re
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
import make_release  # noqa: E402

PKG = "OG_Toonline_Manager"
INSTALLER = "install_OG_Toonline_Manager.py"

try:
    import maya.standalone
    maya.standalone.initialize(name="python")
    import maya.cmds as cmds  # noqa: F401
    HAS_MAYA = True
except Exception:
    HAS_MAYA = False


def _read(name):
    with io.open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _constants(name):
    """Top-level NAME = "string" assignments of a source file."""
    out = {}
    for node in ast.parse(_read(name)).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                out[node.targets[0].id] = ast.literal_eval(node.value)
            except Exception:
                pass
    return out


class VersionTests(unittest.TestCase):
    def test_version_format(self):
        self.assertRegex(make_release.version(), r"^0\.\d+\.\d+$")

    def test_readme_first_line(self):
        first = _read("README.md").splitlines()[0]
        self.assertTrue(first.startswith("# OG_TOONLINE — "), first)
        self.assertIn("（v%s）" % make_release.version(), first)

    def test_changelog_has_this_version(self):
        body = make_release.changelog_section(_read("CHANGELOG.md"), make_release.version())
        self.assertIn("OG_TOONLINE v" + make_release.version(), body)
        self.assertIn("変更点", body)
        self.assertNotIn("## v", body)

    def test_changelog_newest_first(self):
        vers = re.findall(r"^## v(\d+(?:\.\d+)*)\s*$", _read("CHANGELOG.md"), re.M)
        self.assertEqual(vers[0], make_release.version())
        keys = [tuple(int(x) for x in v.split(".")) for v in vers]
        self.assertEqual(keys, sorted(keys, reverse=True))


class InstallerTests(unittest.TestCase):
    def test_constants(self):
        c = _constants(INSTALLER)
        self.assertEqual(c["TOOL"], "OG_TOONLINE")
        self.assertEqual(c["DOC_TAG"], "OG_TOONLINE")
        self.assertEqual(c["GITHUB_REPO"], "ogshaw03/OG_Toonline_Manager")
        self.assertEqual(c["GITHUB_BRANCH"], "main")
        self.assertEqual(c["TIMEOUT"], 20)
        self.assertEqual(c["NOTES_FILE"], "変更点.txt")

    def test_package_constants_match(self):
        src = _read(os.path.join(PKG, "__init__.py"))
        self.assertRegex(src, r'(?m)^_TOOL\s*=\s*"OG_TOONLINE"')
        self.assertRegex(src, r'(?m)^_INSTALLER_FILE\s*=\s*"%s"' % re.escape(INSTALLER))

    def test_dev_block_is_removed(self):
        src = _read(INSTALLER)
        self.assertIn(make_release.DEV_WORD, src)
        out = make_release.strip_dev(src, make_release.PY_MARKS, INSTALLER, required=True)
        self.assertNotIn(make_release.DEV_WORD, out)
        self.assertFalse(re.search(r"(?m)^def _dev_menu_items|^RELOAD\s*=", out), "dev-only code left")
        compile(out, INSTALLER, "exec")      # still valid Python

    def test_strip_dev_errors(self):
        b, e = make_release.PY_MARKS
        with self.assertRaises(make_release.ReleaseError):
            make_release.strip_dev("x\n", make_release.PY_MARKS, "t", required=True)
        with self.assertRaises(make_release.ReleaseError):
            make_release.strip_dev(b + "\nx\n", make_release.PY_MARKS, "t", required=False)
        with self.assertRaises(make_release.ReleaseError):
            make_release.strip_dev("x\n" + e + "\n", make_release.PY_MARKS, "t", required=False)
        with self.assertRaises(make_release.ReleaseError):
            make_release.strip_dev(make_release.DEV_WORD + "\n", make_release.PY_MARKS, "t", required=False)
        self.assertEqual(make_release.strip_dev("a\n" + b + "\nx\n" + e + "\nb\n", make_release.PY_MARKS, "t", True),
                         "a\nb\n")

    def test_user_setup_round_trip(self):
        """Adding twice changes nothing the second time (no new checksum question from Maya), and removing gives
        back the file as it was (LF and CRLF)."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("install_og_us", os.path.join(ROOT, INSTALLER))
        inst = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(inst)
        tmp = tempfile.mkdtemp(prefix="og_us_")
        try:
            path = os.path.join(tmp, "userSetup.py")
            inst._user_setup_path = lambda: path
            for original in (b"", b"print(1)\n", b"print(1)\r\nprint(2)\r\n", b"print(1)"):
                if original:
                    with open(path, "wb") as f:
                        f.write(original)
                elif os.path.exists(path):
                    os.remove(path)
                self.assertEqual(inst._set_user_setup(True), path)
                with open(path, "rb") as f:
                    added = f.read()
                self.assertEqual(added.count(inst._USERSETUP_BEGIN), 1)
                self.assertIn(b"OG_Toonline_Manager.boot()", added)
                if b"\r\n" in original:
                    self.assertNotIn(b"\n", added.replace(b"\r\n", b""))
                self.assertIsNone(inst._set_user_setup(True))          # unchanged: not rewritten
                inst._set_user_setup(False)
                with open(path, "rb") as f:
                    removed = f.read()
                self.assertEqual(removed, original if original.endswith(b"\n") or not original else original + b"\n")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_bridge_points_at_new_installer(self):
        c = _constants("OG_Toonline_Manager_install.py")
        self.assertEqual(c["_INSTALLER"], INSTALLER)
        self.assertEqual(c["_PKG"], PKG)


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="og_release_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_build(self):
        ver = make_release.version()
        target = make_release.build(out_root=self.tmp)
        self.assertEqual(os.path.basename(target), "v" + ver)
        names = set()
        for d, _dirs, files in os.walk(target):
            for f in files:
                names.add(os.path.relpath(os.path.join(d, f), target).replace("\\", "/"))
        for need in (INSTALLER, "README.md", "変更点.txt", "リリース情報.txt", PKG + "/__init__.py",
                     PKG + "/icons/" + PKG + ".png"):
            self.assertIn(need, names)
        self.assertFalse([n for n in names if "/tests/" in n or n.endswith(".pyc") or "__pycache__" in n], names)
        with io.open(os.path.join(target, INSTALLER), encoding="utf-8") as f:
            inst = f.read()
        with io.open(os.path.join(target, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        for text in (inst, readme):
            self.assertNotIn(make_release.DEV_WORD, text)
            self.assertNotIn("dev only", text)
        self.assertNotIn("Follow_Face_Patch", readme)
        with io.open(os.path.join(self.tmp, INSTALLER), encoding="utf-8") as f:
            self.assertEqual(f.read(), inst)
        with io.open(os.path.join(target, "リリース情報.txt"), encoding="utf-8") as f:
            info = f.read()
        self.assertTrue(info.startswith("OG_TOONLINE v" + ver))
        self.assertIn("ファイル（%d 個）" % len(names), info)
        # same version again: refused without --force, rebuilt with it
        with self.assertRaises(make_release.ReleaseError):
            make_release.build(out_root=self.tmp)
        make_release.build(out_root=self.tmp, force=True)


@unittest.skipUnless(HAS_MAYA, "needs mayapy")
class MayaTests(unittest.TestCase):
    def test_import_package(self):
        import importlib
        mod = importlib.import_module(PKG)
        self.assertEqual(mod.__version__, make_release.version())
        self.assertEqual(os.path.normcase(os.path.dirname(os.path.dirname(os.path.abspath(mod.__file__)))),
                         os.path.normcase(ROOT))
        self.assertEqual(os.path.normcase(mod._installer_path()), os.path.normcase(os.path.join(ROOT, INSTALLER)))
        self.assertTrue(callable(mod.open_versions))
        self.assertEqual(mod._clamp_list_height(5), mod.LIST_HEIGHT_MIN)

    def test_installer_reads_this_folder(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("install_og_test", os.path.join(ROOT, INSTALLER))
        inst = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(inst)
        self.assertEqual(inst.version_of(ROOT), make_release.version())
        self.assertTrue(inst.is_dev(ROOT))
        self.assertEqual([t for t, _c in inst._menu_items(ROOT)], ["読み込み直して起動"])
        self.assertEqual(inst.version_key("0.1.10") > inst.version_key("0.1.9"), True)


if __name__ == "__main__":
    unittest.main()
