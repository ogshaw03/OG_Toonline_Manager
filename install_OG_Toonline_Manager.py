# -*- coding: utf-8 -*-
"""OG_TOONLINE のインストーラー。

このファイルを Maya（2022 以降）のビューポートにドラッグ＆ドロップしてください。

ドロップすると「OG_TOONLINE のインストール」の画面が出ます。
* GitHub（https://github.com/ogshaw03/OG_Toonline_Manager）にあるバージョンの一覧から、入れるバージョンを選べます
  （新しいものも古いものも選べます）。選んだバージョンは
  <ユーザーの Maya フォルダ>/OG_Toonline_Manager/versions/ にダウンロードします。
* このファイルの隣に OG_Toonline_Manager フォルダがあるときは、そのフォルダをそのまま使うこともできます（インターネットなし）。

インストールでは、次のことをします。
1. Maya のモジュールファイル <ユーザーの Maya フォルダ>/modules/OG_Toonline_Manager.mod を作ります。
   これで Maya を再起動しても OG_TOONLINE が読み込めます。
2. 今開いているシェルフに「OG_TOONLINE」ボタンを追加します。
3. Maya の起動時に隠れ線の準備をする数行を userSetup.py に書き足します（ウィンドウは開きません）。
4. 前の入れ方（OG_Toonline_Manager_install.py）で scripts フォルダに置いた OG_Toonline_Manager.py と
   シェルフの「OGToon」ボタンを外します（ファイルは OG_Toonline_Manager.py.old に名前を変えて残します）。
5. OG_TOONLINE を開きます（開いていた OG_TOONLINE は閉じて、選んだバージョンで開き直します）。

OG_TOONLINE の右上の ⋮ →「バージョン...」からも、同じ画面を開けます。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import urllib.parse
import urllib.request

TOOL = "OG_TOONLINE"
DOC_TAG = "OG_TOONLINE"
PKG = "OG_Toonline_Manager"
MOD_NAME = PKG + ".mod"
INSTALLER = "install_" + PKG + ".py"
HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
GITHUB_REPO = "ogshaw03/OG_Toonline_Manager"
GITHUB_BRANCH = "main"
API = "https://api.github.com/repos/" + GITHUB_REPO
RAW = "https://raw.githubusercontent.com/%s/%s/" % (GITHUB_REPO, GITHUB_BRANCH)
TIMEOUT = 20
NOTES_FILE = "変更点.txt"           # in each release folder (make_release.py writes it from CHANGELOG.md)
OLD_SHELF_LABEL = "OGToon"          # the button of the previous installer (OG_Toonline_Manager_install.py)

LAUNCH = '''import sys
_p = r"{root}"
if _p not in sys.path:
    sys.path.append(_p)
import OG_Toonline_Manager
OG_Toonline_Manager.show()
'''


# ---------------------------------------------------------------------------
# versions
# ---------------------------------------------------------------------------
def version_of(root):
    """__version__ of the OG_Toonline_Manager folder under ``root`` (None when there is none)."""
    if not root:
        return None
    try:
        with open(os.path.join(root, PKG, "__init__.py"), encoding="utf-8") as f:
            for line in f:
                if line.startswith("__version__"):
                    return line.split("=")[1].strip().strip("\"'")
    except OSError:
        pass
    return None


def version_key(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def is_dev(root):
    """The development source (the release folders have no tests)."""
    return os.path.isdir(os.path.join(root, PKG, "tests"))


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": TOOL + "-installer",
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.read()


def remote_versions():
    """Versions on GitHub, newest first: the release folders v<version>/."""
    items = json.loads(_get(API + "/contents/?ref=" + GITHUB_BRANCH).decode("utf-8"))
    vers = [d["name"][1:] for d in items if d.get("type") == "dir" and re.match(r"^v\d+(\.\d+)*$", d.get("name", ""))]
    return sorted(vers, key=version_key, reverse=True)


def release_notes():
    """{version: text} from the GitHub release pages (empty when none / offline)."""
    try:
        rels = json.loads(_get(API + "/releases?per_page=100").decode("utf-8"))
    except Exception:
        return {}
    return {r.get("tag_name", "").lstrip("v"): (r.get("body") or "").strip() for r in rels if r.get("tag_name")}


def folder_notes(version):
    """The 変更点.txt of the release folder v<version>/ on GitHub ("" when none)."""
    try:
        return _get(RAW + urllib.parse.quote("v%s/%s" % (version, NOTES_FILE))).decode("utf-8").strip()
    except Exception:
        return ""


def local_notes(root):
    try:
        with open(os.path.join(root, NOTES_FILE), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def versions_dir():
    import maya.cmds as cmds
    return os.path.join(cmds.internalVar(userAppDir=True), PKG, "versions").replace("\\", "/")


def download(version, progress=None, dest=None):
    """Download the release folder v<version>/ from GitHub to
    <versions_dir>/v<version>/ and return that folder.  An existing complete
    download is reused.  ``progress(done, total)``."""
    dest = dest or versions_dir()
    target = os.path.join(dest, "v" + version).replace("\\", "/")
    if version_of(target) == version and os.path.isfile(os.path.join(target, INSTALLER)):
        return target
    tree = json.loads(_get(API + "/git/trees/%s?recursive=1" % GITHUB_BRANCH).decode("utf-8"))
    prefix = "v%s/" % version
    files = [t["path"] for t in tree.get("tree", []) if t.get("type") == "blob" and t["path"].startswith(prefix)]
    if not files:
        raise RuntimeError("GitHub に v%s がありません" % version)
    if tree.get("truncated"):
        raise RuntimeError("GitHub のファイルの一覧が大きすぎて、全部を取れませんでした")
    part = target + ".part"
    if os.path.isdir(part):
        shutil.rmtree(part)
    for i, path in enumerate(files):
        data = _get(RAW + urllib.parse.quote(path))
        out = os.path.join(part, path[len(prefix):])
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(data)
        if progress:
            progress(i + 1, len(files))
    if version_of(part) != version:
        shutil.rmtree(part, ignore_errors=True)
        raise RuntimeError("ダウンロードした v%s の中身が正しくありません（%s/__init__.py のバージョンが %s）"
                           % (version, PKG, version_of(part)))
    if os.path.isdir(target):
        shutil.rmtree(target)
    os.rename(part, target)
    return target


# ---------------------------------------------------------------------------
# module file / shelf / startup hook
# ---------------------------------------------------------------------------
def mod_path():
    import maya.cmds as cmds
    return os.path.join(cmds.internalVar(userAppDir=True), "modules", MOD_NAME).replace("\\", "/")


def installed_root():
    """Root written in an existing OG_Toonline_Manager.mod (None when not installed)."""
    path = mod_path()
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("+"):
                parts = line.split(None, 3)
                return parts[3] if len(parts) > 3 else ""
    return ""


def _write_mod(root):
    path = mod_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("+ %s %s %s\n" % (TOOL, version_of(root) or "0.0.0", root))
        f.write("PYTHONPATH+:=.\n")
    return path


def _shelf_top():
    import maya.mel as mel
    return mel.eval("$_og_tmp = $gShelfTopLevel")


def _remove_buttons():
    """Remove this tool's shelf buttons (docTag) and the previous installer's "OGToon" buttons."""
    import maya.cmds as cmds
    top = _shelf_top()
    removed = 0
    for shelf in cmds.tabLayout(top, query=True, childArray=True) or []:
        for b in cmds.shelfLayout(shelf, query=True, childArray=True) or []:
            if cmds.objectTypeUI(b) != "shelfButton":
                continue
            if (cmds.shelfButton(b, query=True, docTag=True) == DOC_TAG
                    or cmds.shelfButton(b, query=True, label=True) == OLD_SHELF_LABEL):
                cmds.deleteUI(b)
                removed += 1
    return removed


def _menu_items(root):
    """Right-click items of the shelf button."""
    dev = globals().get("_dev_menu_items")
    return dev(root) if dev is not None and is_dev(root) else []


# >>> dev only: make_release.py removes this block from the release
RELOAD = '''import sys
_p = r"{root}"
_m = sys.modules.get("OG_Toonline_Manager")
if _m is not None and hasattr(_m, "_close_tool_windows"):
    try:
        _m._close_tool_windows()
    except Exception as _e:
        print("[OG_TOONLINE] close: %s" % _e)
for _k in [k for k in list(sys.modules) if k == "OG_Toonline_Manager" or k.startswith("OG_Toonline_Manager.")]:
    del sys.modules[_k]
if _p in sys.path:
    sys.path.remove(_p)
sys.path.insert(0, _p)
import OG_Toonline_Manager
print("[OG_TOONLINE] v%s を読み込み直しました（%s）" % (OG_Toonline_Manager.__version__, _p))
OG_Toonline_Manager.show()
'''


def _dev_menu_items(root):
    """Development source only: reload the package from ``root`` and reopen the window."""
    return [("読み込み直して起動", RELOAD.format(root=root))]
# <<< dev only


def _add_button(root):
    import maya.cmds as cmds
    top = _shelf_top()
    shelf = cmds.tabLayout(top, query=True, selectTab=True)
    cmds.setParent(top + "|" + shelf)
    items = _menu_items(root)
    kwargs = dict(label=TOOL, annotation="OG_TOONLINE（輪郭線の生成と調整）を開きます",
                  command=LAUNCH.format(root=root), sourceType="python", docTag=DOC_TAG)
    if items:
        kwargs.update(annotation=kwargs["annotation"] + "。右クリック：" + "・".join(t for t, _ in items),
                      menuItem=items, menuItemPython=list(range(len(items))))
    icon = root + "/" + PKG + "/icons/" + PKG + ".png"
    if os.path.isfile(icon):
        kwargs["image"] = icon
    else:
        kwargs.update(image="pythonFamily.png", imageOverlayLabel="OGT")
    button = cmds.shelfButton(**kwargs)
    cmds.saveAllShelves(top)
    return shelf, button


# userSetup.py: hidden lines are drawn by a render override that the tool registers. Without this hook it only
# exists after the tool window has been opened once in the Maya session, so a playblast right after launch would
# miss hidden lines.  ASCII only (userSetup.py may be read with the locale encoding), skips batch mode, replaced
# in place on every install.  Same markers as the previous installer, so its block is replaced too.
# Keep the block byte for byte the same as the previous installer's: Maya 2022+ keeps a checksum of userSetup.py
# (SafeModeUserSetupHash) and asks the user to confirm at startup whenever the file changes.  An unchanged
# block means no rewrite and no question for people who already had it.
_USERSETUP_BEGIN = b"# >>> OG_Toonline_Manager startup >>>"
_USERSETUP_END = b"# <<< OG_Toonline_Manager startup <<<"
_USERSETUP_BODY = b"""# Added by OG_Toonline_Manager_install.py. Prepares hidden lines at Maya
# startup (no UI). Delete the lines between these markers to disable.
def _og_toonline_boot():
    try:
        import OG_Toonline_Manager
        OG_Toonline_Manager.boot()
    except Exception as _og_exc:
        print("[OG_Toonline_Manager] startup skipped: %s" % _og_exc)
try:
    import maya.cmds as _og_cmds
    import maya.utils as _og_utils
    if not _og_cmds.about(batch=True):
        _og_utils.executeDeferred(_og_toonline_boot)
except Exception:
    pass
"""


def _user_setup_path():
    import maya.cmds as cmds
    return os.path.join(cmds.internalVar(userScriptDir=True), "userSetup.py")


def _write_bytes(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp_og"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def _set_user_setup(add):
    """Add (or refresh) / remove the startup block in <user scripts>/userSetup.py.
    The rest of the file is kept byte for byte.  Returns the path when it changed."""
    path = _user_setup_path()
    data = b""
    if os.path.exists(path):
        with open(path, "rb") as f:
            data = f.read()
    nl = b"\r\n" if b"\r\n" in data else b"\n"
    block = (_USERSETUP_BEGIN + b"\n" + _USERSETUP_BODY + _USERSETUP_END + b"\n").replace(b"\n", nl)
    start = data.find(_USERSETUP_BEGIN)
    end = data.find(_USERSETUP_END, start + 1) if start >= 0 else -1
    if start >= 0 and end > start:
        end = data.find(b"\n", end)
        end = len(data) if end < 0 else end + 1
        head = data[:start]
        if not add and head.endswith(nl + nl):
            head = head[:-len(nl)]          # the blank line that adding put before the block
        new = head + (block if add else b"") + data[end:]
    elif add:
        sep = b"" if (not data or data.endswith(b"\n")) else nl
        new = data + sep + (nl if data else b"") + block
    else:
        new = data
    if new != data:
        _write_bytes(path, new)
        return path
    return None


def _retire_old_install():
    """The previous installer (OG_Toonline_Manager_install.py) copied the tool as one file into the Maya
    scripts folder.  Rename it (and drop its bytecode) so that it does not shadow the package.
    Returns the renamed files."""
    import maya.cmds as cmds
    moved = []
    folders = {cmds.internalVar(userScriptDir=True)}
    for d in sorted(folders):
        old = os.path.join(d, PKG + ".py")
        if os.path.isfile(old):
            bak = old + ".old"
            try:
                if os.path.exists(bak):
                    os.remove(bak)
                os.rename(old, bak)
                moved.append(old.replace("\\", "/"))
            except OSError as exc:
                print("[%s] 前の入れ方のファイルを外せませんでした: %s（%s）" % (TOOL, old, exc))
        cache = os.path.join(d, "__pycache__")
        if os.path.isdir(cache):
            for name in os.listdir(cache):
                if name.startswith(PKG + ".") and name.endswith(".pyc"):
                    try:
                        os.remove(os.path.join(cache, name))
                    except OSError:
                        pass
    return moved


def _message(text):
    import maya.cmds as cmds
    print("[%s] %s" % (TOOL, text.replace("\n", " ")))
    try:
        cmds.inViewMessage(assistMessage=text.replace("\n", "<br>"), position="midCenter", fade=True,
                           fadeStayTime=4000)
    except RuntimeError:
        pass


def _close_panel():
    """Close the open OG_TOONLINE windows (the loaded module tidies its viewport override and scene jobs)."""
    mod = sys.modules.get(PKG)
    if mod is not None and hasattr(mod, "_close_tool_windows"):
        try:
            mod._close_tool_windows()
        except Exception as exc:
            print("[%s] ウィンドウを閉じられませんでした: %s" % (TOOL, exc))


def _load(root):
    """Use the OG_Toonline_Manager under ``root`` in this Maya session: other
    OG_Toonline_Manager folders leave sys.path and the loaded modules are dropped."""
    norm = os.path.normcase(os.path.normpath(root))
    sys.path[:] = [p for p in sys.path if os.path.normcase(os.path.normpath(p or ".")) == norm
                   or not os.path.isfile(os.path.join(p or ".", PKG, "__init__.py"))]
    if root in sys.path:
        sys.path.remove(root)
    sys.path.insert(0, root)
    for k in [k for k in list(sys.modules) if k == PKG or k.startswith(PKG + ".")]:
        del sys.modules[k]
    import importlib
    return importlib.import_module(PKG)


# ---------------------------------------------------------------------------
def install(root=HERE, launch=True):
    """Register ``root`` (a folder with OG_Toonline_Manager/), add the shelf button and
    (optionally) open OG_TOONLINE from it."""
    root = root.replace("\\", "/")
    if not version_of(root):
        raise RuntimeError("%s フォルダが見つかりません: %s" % (PKG, root))
    _close_panel()
    path = _write_mod(root)
    moved = _retire_old_install()
    _remove_buttons()
    shelf, _button = _add_button(root)
    try:
        _set_user_setup(True)
    except Exception as exc:  # non-fatal: the tool still works when opened
        print("[%s] userSetup.py に起動時の準備を書けませんでした: %s" % (TOOL, exc))
    tool = _load(root)
    _message("%s v%s をインストールしました。\nシェルフ「%s」にボタンを追加しました。" % (TOOL, version_of(root), shelf))
    print("[%s] モジュールファイル: %s（%s）" % (TOOL, path, root))
    for f in moved:
        print("[%s] 前の入れ方のファイルを %s.old に名前を変えました" % (TOOL, f))
    if launch:
        tool.show()
    return path


def uninstall():
    """Remove the module file, the shelf buttons and the startup block (downloaded versions are kept)."""
    import maya.cmds as cmds
    path = mod_path()
    if os.path.isfile(path):
        os.remove(path)
    removed = _remove_buttons()
    cmds.saveAllShelves(_shelf_top())
    try:
        _set_user_setup(False)
    except Exception as exc:
        print("[%s] userSetup.py の起動時の準備を消せませんでした: %s" % (TOOL, exc))
    _close_panel()
    _message("%s をアンインストールしました。\nシェルフのボタン %d 個と、モジュールファイルを削除しました。" % (TOOL, removed))
    return removed


# ---------------------------------------------------------------------------
# the dialog
# ---------------------------------------------------------------------------
def _qt():
    try:
        from PySide6 import QtCore, QtWidgets
        from shiboken6 import wrapInstance
    except ImportError:
        from PySide2 import QtCore, QtWidgets
        from shiboken2 import wrapInstance
    return QtCore, QtWidgets, wrapInstance


def _main_window():
    import maya.OpenMayaUI as omui
    _QtCore, QtWidgets, wrapInstance = _qt()
    return wrapInstance(int(omui.MQtUtil.mainWindow()), QtWidgets.QWidget)


def make_dialog(parent=None, remote=None, notes=None):
    """The 「OG_TOONLINE のインストール」 dialog.  ``remote`` / ``notes``: the
    GitHub versions / release notes (read from GitHub when None)."""
    QtCore, QtWidgets, _wrap = _qt()

    dlg = QtWidgets.QDialog(parent or _main_window())
    dlg.setWindowTitle("%s のインストール" % TOOL)
    dlg.resize(460, 420)
    lay = QtWidgets.QVBoxLayout(dlg)
    current = installed_root()
    cur_ver = version_of(current) if current else None
    if current:
        now = "インストール済み: v%s\n%s" % (cur_ver or "?", current)
    else:
        now = "まだインストールされていません。"
    lay.addWidget(QtWidgets.QLabel(now))
    lay.addWidget(QtWidgets.QLabel("入れるバージョンを選んでください。"))
    lst = QtWidgets.QListWidget()
    lay.addWidget(lst, 1)
    info = QtWidgets.QPlainTextEdit()
    info.setReadOnly(True)
    info.setMaximumHeight(130)
    lay.addWidget(info)
    error = ""
    if remote is None:
        try:
            remote = remote_versions()
        except Exception as exc:
            remote, error = [], str(exc)
    if notes is None:
        notes = release_notes() if remote else {}

    def add(text, kind, value, note):
        it = QtWidgets.QListWidgetItem(text)
        it.setData(QtCore.Qt.UserRole, (kind, value, note))
        lst.addItem(it)
        return it

    def same(a, b):
        return a and b and os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))

    for i, v in enumerate(remote):
        tags = (["最新"] if i == 0 else []) + (["インストール済み"] if v == cur_ver and current
                                               and not is_dev(current) else [])
        # the release page's text, else the folder's 変更点.txt (read when chosen)
        add("v%s%s" % (v, ("（%s）" % "・".join(tags)) if tags else ""), "remote", v, notes.get(v) or None)
    local = version_of(HERE)
    if local:
        tags = ["このファイルのフォルダ"] + (["開発用"] if is_dev(HERE) else []) + (["インストール済み"] if same(current, HERE) else [])
        text = "ダウンロードせずに、このフォルダをそのまま使います:\n%s" % HERE
        if local_notes(HERE):
            text = local_notes(HERE) + "\n\n" + text
        add("v%s（%s）" % (local, "・".join(tags)), "local", HERE, text)
    if not remote:
        if error:
            it = add("（GitHub に接続できません）", "none", None,
                     "GitHub のバージョンの一覧を読めませんでした。\n" + error)
        else:
            it = add("（GitHub にはまだバージョンがありません）", "none", None,
                     "GitHub（https://github.com/%s）には、まだダウンロードできるバージョンがありません。" % GITHUB_REPO)
        it.setFlags(QtCore.Qt.NoItemFlags)

    def show_notes(it, _prev=None):
        if it is None:
            info.setPlainText("")
            return
        kind, value, note = it.data(QtCore.Qt.UserRole)
        if note is None:
            note = folder_notes(value) or "（変更点の説明はありません）"
            note += "\n\nGitHub の v%s/ をダウンロードしてインストールします。" % value
            it.setData(QtCore.Qt.UserRole, (kind, value, note))
        info.setPlainText(note)
    lst.currentItemChanged.connect(show_notes)
    for i in range(lst.count()):
        if lst.item(i).flags() & QtCore.Qt.ItemIsEnabled:
            lst.setCurrentRow(i)
            break
    else:
        if lst.count():
            show_notes(lst.item(0))

    row = QtWidgets.QHBoxLayout()
    b_install = QtWidgets.QPushButton("インストール")
    b_uninstall = QtWidgets.QPushButton("アンインストール")
    b_uninstall.setEnabled(current is not None)
    b_close = QtWidgets.QPushButton("閉じる")
    row.addWidget(b_uninstall)
    row.addStretch(1)
    row.addWidget(b_install)
    row.addWidget(b_close)
    lay.addLayout(row)
    dlg.result_root = None

    def do_install():
        it = lst.currentItem()
        if it is None or not (it.flags() & QtCore.Qt.ItemIsEnabled):
            return
        kind, value, _note = it.data(QtCore.Qt.UserRole)
        root = value
        try:
            if kind == "remote":
                bar = QtWidgets.QProgressDialog("v%s をダウンロードしています..." % value, None, 0, 100, dlg)
                bar.setWindowTitle(TOOL)
                bar.setMinimumDuration(0)

                def progress(done, total):
                    bar.setValue(int(100.0 * done / total))
                    QtWidgets.QApplication.processEvents()
                try:
                    root = download(value, progress)
                finally:
                    bar.close()
            install(root)
        except Exception as exc:
            QtWidgets.QMessageBox.warning(dlg, TOOL, "インストールできませんでした:\n%s" % exc)
            return
        dlg.result_root = root
        dlg.accept()

    def do_uninstall():
        if QtWidgets.QMessageBox.question(dlg, TOOL, "%s をアンインストールしますか？\n"
                                          "（シェルフのボタンとモジュールファイルを削除します）" % TOOL) \
                != QtWidgets.QMessageBox.Yes:
            return
        uninstall()
        dlg.accept()

    b_install.clicked.connect(do_install)
    b_uninstall.clicked.connect(do_uninstall)
    b_close.clicked.connect(dlg.reject)
    lst.itemDoubleClicked.connect(lambda _it: do_install())
    dlg.list_widget, dlg.info, dlg.install_button, dlg.uninstall_button = lst, info, b_install, b_uninstall
    return dlg


def _exec(dlg):
    run = getattr(dlg, "exec", None) or getattr(dlg, "exec_")
    return run()


def show_dialog(parent=None):
    return _exec(make_dialog(parent))


def onMayaDroppedPythonFile(obj):
    """Called by Maya when this file is dropped onto the viewport."""
    show_dialog()
    return True
