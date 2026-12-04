# -*- coding: utf-8 -*-
"""OG_TOONLINE のリリースを作る（OG_Tools 共通のリリースのしかた）。

    python make_release.py            release/v<ver>/ と release/install_OG_Toonline_Manager.py を作る
    python make_release.py --force    同じ版のフォルダがあっても作り直す

release/v<ver>/ の中身:
    install_OG_Toonline_Manager.py   開発用の部分（# >>> dev only 〜 # <<< dev only）を除いたインストーラー
    OG_Toonline_Manager/             本体（tests・__pycache__・*.pyc は除く）
    README.md                        開発用の部分（<!-- >>> dev only --> 〜 <!-- <<< dev only -->）を除いた説明書
    変更点.txt                        CHANGELOG.md の「## v<ver>」の節
    リリース情報.txt                   版・作った日時・インストールのしかた・ファイルの一覧

次のときは止まる: 開発用の印が無い・閉じていない／取り除いたあとに「読み込み直して起動」が残っている／
CHANGELOG.md に「## v<ver>」の節が無い／README.md の 1 行目に（v<ver>）が無い／同じ版のフォルダがある（--force なし）。
"""
from __future__ import annotations

import datetime
import io
import os
import re
import shutil
import sys

TOOL = "OG_TOONLINE"
PKG = "OG_Toonline_Manager"
INSTALLER = "install_" + PKG + ".py"
ROOT = os.path.dirname(os.path.abspath(__file__))
NOTES_FILE = "変更点.txt"
INFO_FILE = "リリース情報.txt"
DEV_WORD = "読み込み直して起動"
PY_MARKS = ("# >>> dev only", "# <<< dev only")
MD_MARKS = ("<!-- >>> dev only -->", "<!-- <<< dev only -->")
SKIP_DIRS = {"tests", "__pycache__"}


class ReleaseError(RuntimeError):
    pass


def _read(path):
    with io.open(path, encoding="utf-8", newline="") as f:
        return f.read()


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def version(root=ROOT):
    for line in _read(os.path.join(root, PKG, "__init__.py")).splitlines():
        if line.startswith("__version__"):
            return line.split("=")[1].strip().strip("\"'")
    raise ReleaseError("%s/__init__.py に __version__ がありません" % PKG)


def strip_dev(text, marks, name, required):
    """Remove the dev-only blocks (marker lines included).  Markers must start the line."""
    begin, end = marks
    out, inside, found = [], False, 0
    for n, line in enumerate(text.splitlines(True), 1):
        if line.startswith(begin):
            if inside:
                raise ReleaseError("%s %d 行目: 開発用の印が閉じる前にもう一度始まっています" % (name, n))
            inside, found = True, found + 1
            continue
        if line.startswith(end):
            if not inside:
                raise ReleaseError("%s %d 行目: 始まりの無い開発用の閉じる印があります" % (name, n))
            inside = False
            continue
        if not inside:
            out.append(line)
    if inside:
        raise ReleaseError("%s: 開発用の印が閉じていません" % name)
    if required and not found:
        raise ReleaseError("%s: 開発用の印が見つかりません" % name)
    result = "".join(out)
    if DEV_WORD in result:
        raise ReleaseError("%s: 開発用の部分（%s）が残っています" % (name, DEV_WORD))
    return result


def changelog_section(text, ver):
    """The body of the "## v<ver>" section of CHANGELOG.md (without the heading)."""
    lines = text.splitlines()
    head = "## v" + ver
    try:
        i = next(k for k, l in enumerate(lines) if l.strip() == head)
    except StopIteration:
        raise ReleaseError("CHANGELOG.md に「%s」の節がありません" % head)
    body = []
    for l in lines[i + 1:]:
        if re.match(r"^## v\d", l):
            break
        body.append(l)
    body = "\n".join(body).strip()
    if not body:
        raise ReleaseError("CHANGELOG.md の「%s」の節が空です" % head)
    return body + "\n"


def _package_files(root):
    base = os.path.join(root, PKG)
    for d, dirs, files in os.walk(base):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        for f in sorted(files):
            if f.endswith(".pyc"):
                continue
            yield os.path.relpath(os.path.join(d, f), root).replace("\\", "/")


def build(root=ROOT, out_root=None, force=False, now=None):
    """Make <out_root>/v<ver>/ and <out_root>/install_OG_Toonline_Manager.py.  Returns the version folder."""
    ver = version(root)
    out_root = out_root or os.path.join(root, "release")
    readme = _read(os.path.join(root, "README.md"))
    first = readme.splitlines()[0] if readme else ""
    if "（v%s）" % ver not in first:
        raise ReleaseError("README.md の 1 行目に（v%s）がありません: %s" % (ver, first))
    notes = changelog_section(_read(os.path.join(root, "CHANGELOG.md")), ver)
    installer = strip_dev(_read(os.path.join(root, INSTALLER)), PY_MARKS, INSTALLER, required=True)
    readme = strip_dev(readme, MD_MARKS, "README.md", required=False)

    target = os.path.join(out_root, "v" + ver)
    if os.path.exists(target):
        if not force:
            raise ReleaseError("%s はもうあります（作り直すときは --force）" % target)
        shutil.rmtree(target)
    files = []
    for rel in _package_files(root):
        dst = os.path.join(target, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(root, rel), dst)
        files.append(rel)
    _write(os.path.join(target, INSTALLER), installer)
    _write(os.path.join(target, "README.md"), readme)
    _write(os.path.join(target, NOTES_FILE), notes)
    files += [INSTALLER, "README.md", NOTES_FILE]
    now = now or datetime.datetime.now()
    info = ["%s v%s" % (TOOL, ver),
            "作成日時: %s" % now.strftime("%Y-%m-%d %H:%M"),
            "",
            "インストール: %s を Maya（2022 以降）のビューポートにドラッグ＆ドロップし、バージョンを選んで「インストール」。" % INSTALLER,
            "インストールのあとは、%s の右上の ⋮ →「バージョン...」で、ほかのバージョンに切り替えられます。" % TOOL,
            "",
            "ファイル（%d 個）" % (len(files) + 1)]
    info += ["  " + f for f in sorted(files + [INFO_FILE])]
    _write(os.path.join(target, INFO_FILE), "\n".join(info) + "\n")
    _write(os.path.join(out_root, INSTALLER), installer)
    return target


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        target = build(force="--force" in argv)
    except ReleaseError as exc:
        print("止めました: %s" % exc)
        return 1
    print("作りました: %s" % target)
    print("            %s" % os.path.join(os.path.dirname(target), INSTALLER))
    return 0


if __name__ == "__main__":
    sys.exit(main())
