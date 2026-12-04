# -*- coding: utf-8 -*-
"""（前の入れ方）OG_Toonline_Manager_install.py — 新しいインストーラーへの橋渡し。

v0.1.59 から、OG_TOONLINE は install_OG_Toonline_Manager.py で入れます
（ドラッグ＆ドロップで「OG_TOONLINE のインストール」の画面。入れたあとはツールの ⋮ →「バージョン...」）。

このファイルは、前の入れ方のまま残っている次の操作から呼ばれたときに、新しい入れ方へ切り替えるために残しています。
* 前の版のツールの ⋮ →「最新を取得」「バージョン選択…」（開発ブランチの先端を選んだとき）
* シェルフの「OGToon」ボタンの右クリック →「Update from GitHub」
* このファイルを Maya のビューポートにドロップしたとき

呼ばれると、開発ブランチの同じコミットから本体とインストーラーを
<ユーザーの Maya フォルダ>/OG_Toonline_Manager/versions/dev-<コミット>/ にダウンロードし、
新しいインストーラーで入れます（モジュールファイル・シェルフの「OG_TOONLINE」ボタン。前の「OGToon」ボタンと
scripts フォルダの OG_Toonline_Manager.py は外します）。
ドロップしたときに隣に install_OG_Toonline_Manager.py があれば、その画面を開きます。
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import urllib.parse
import urllib.request

_REPO = "ogshaw03/OG_Toonline_Manager"
_DEV_BRANCH = "claude/repository-handoff-review-k54kwk"
_PKG = "OG_Toonline_Manager"
_INSTALLER = "install_OG_Toonline_Manager.py"
_API = "https://api.github.com/repos/" + _REPO
_RAW = "https://raw.githubusercontent.com/" + _REPO + "/"
_TIMEOUT = 30


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "OG_TOONLINE-installer",
                                               "Accept": "application/vnd.github+json",
                                               "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as r:
        return r.read()


def _load_installer(path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("install_" + _PKG, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _resolve_ref():
    """The commit to take: the one the previous tool chose (OG_TOONLINE_MANAGER_REF), else the dev branch tip."""
    ref = os.environ.get("OG_TOONLINE_MANAGER_REF", "").strip()
    if ref:
        return ref
    data = json.loads(_get(_API + "/branches/" + urllib.parse.quote(_DEV_BRANCH, safe="")).decode("utf-8"))
    return data["commit"]["sha"]


def _download_dev(ref):
    """Download the installer and the package (without tests) of commit ``ref`` to
    <userAppDir>/OG_Toonline_Manager/versions/dev-<sha7>/ and return that folder."""
    import maya.cmds as cmds
    tree = json.loads(_get(_API + "/git/trees/%s?recursive=1" % urllib.parse.quote(ref, safe="")).decode("utf-8"))
    sha = tree.get("sha") or ref
    files = [t["path"] for t in tree.get("tree", []) if t.get("type") == "blob"
             and (t["path"] == _INSTALLER or (t["path"].startswith(_PKG + "/")
                                               and not t["path"].startswith(_PKG + "/tests/")))]
    if _INSTALLER not in files or (_PKG + "/__init__.py") not in files:
        raise RuntimeError("このコミット（%s）には新しいインストーラーがありません" % ref)
    if tree.get("truncated"):
        raise RuntimeError("GitHub のファイルの一覧が大きすぎて、全部を取れませんでした")
    dest = os.path.join(cmds.internalVar(userAppDir=True), _PKG, "versions").replace("\\", "/")
    target = "%s/dev-%s" % (dest, sha[:7])
    part = target + ".part"
    if os.path.isdir(part):
        shutil.rmtree(part)
    for path in files:
        data = _get(_RAW + sha + "/" + urllib.parse.quote(path))
        out = os.path.join(part, path)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(data)
    if os.path.isdir(target):
        shutil.rmtree(target)
    os.rename(part, target)
    return target


def _from_github(launch):
    """Switch to the new way of installing, from the dev branch on GitHub."""
    import maya.cmds as cmds
    try:
        ref = _resolve_ref()
        print("[OG_TOONLINE] 新しい入れ方に切り替えます（%s の %s）" % (_DEV_BRANCH, ref[:10]))
        root = _download_dev(ref)
        _load_installer(os.path.join(root, _INSTALLER)).install(root, launch=launch)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        cmds.confirmDialog(title="OG_TOONLINE",
                           message=("新しい入れ方に切り替えられませんでした:\n%s\n\n"
                                    "%s を GitHub（https://github.com/%s）から保存して、"
                                    "Maya のビューポートにドラッグ＆ドロップしてください。") % (exc, _INSTALLER, _REPO),
                           button=["OK"])
    finally:
        os.environ.pop("OG_TOONLINE_MANAGER_REF", None)


def onMayaDroppedPythonFile(*_args):
    here = os.path.dirname(os.path.abspath(__file__))
    local = os.path.join(here, _INSTALLER)
    if os.path.isfile(local):
        _load_installer(local).show_dialog()
    else:
        _from_github(launch=True)
    return True


# The previous tool and the previous shelf button run this file from GitHub with __file__ = "<github>".
# The previous tool sets OG_TOONLINE_MANAGER_REF and reopens the window itself afterwards.
if globals().get("__file__") == "<github>":
    _from_github(launch=not os.environ.get("OG_TOONLINE_MANAGER_REF"))
