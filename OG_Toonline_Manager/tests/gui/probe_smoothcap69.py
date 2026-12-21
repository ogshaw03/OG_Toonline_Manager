# -*- coding: utf-8 -*-
"""mayapy: 線のスムースメッシュプレビューの段数の上限（v0.1.69）。利用者のシーン（保存しない）で:
- ensure_smooth_caps が前の版の線に上限を入れる（Undo 1 回で戻る）。かかる時間
- 既定（OFF）: 線の段数 = min(元の段数, 1)。ON: 線の段数 = 元の段数。元の段数・表示を変えると付いてくる
- 2 回目は何もしない
使い方: mayapy probe_smoothcap69.py <リポジトリ> <シーン>"""
import sys
import time
import maya.standalone
maya.standalone.initialize(name="python")
import maya.cmds as cmds

REPO, SCENE = sys.argv[1], sys.argv[2]
sys.path.insert(0, REPO)
import OG_Toonline_Manager as m

cmds.file(SCENE, open=True, force=True, prompt=False, executeScriptNodes=False, ignoreVersion=True)
lines = sorted(t for t in cmds.ls(type="transform", long=True) or [] if cmds.attributeQuery(m.TAG, node=t, exists=True))
shells = [l for l in lines if not cmds.attributeQuery(m.EDGE_TAG, node=l, exists=True)]


def check():
    bad, n = [], 0
    for ln in shells:
        src = m._line_src_shape(ln)
        sh = m._mesh_shape_of(ln)
        if not src or src == sh:
            continue
        n += 1
        sl = cmds.getAttr(src + ".smoothLevel")
        want = sl if m._line_smooth_full() else min(sl, 1)
        got = cmds.getAttr(sh + ".smoothLevel")
        if got != want or not m._smooth_cap_node(ln) or cmds.getAttr(sh + ".displaySmoothMesh") != cmds.getAttr(src + ".displaySmoothMesh"):
            bad.append((ln.split("|")[-1], got, want))
    return n, bad


def capped():
    return sum(1 for l in shells if m._smooth_cap_node(l))


ok = True
t0 = time.time()
n = m.ensure_smooth_caps(lines)
print("capped %d of %d (%.2fs)" % (n, len(shells), time.time() - t0))
cnt, bad = check()
print("default (light): checked %d, wrong %d %s" % (cnt, len(bad), bad[:4])); ok = ok and not bad and cnt > 0
t0 = time.time()
n2 = m.ensure_smooth_caps(lines)
print("second call: %d (%.2fs)" % (n2, time.time() - t0)); ok = ok and n2 == 0
cmds.undo()
print("one undo -> capped lines left", capped()); ok = ok and capped() == 0
cmds.redo()
cnt, bad = check(); ok = ok and not bad
m.set_line_smooth_full(True)
cnt, bad = check()
print("full: wrong %d %s" % (len(bad), bad[:4])); ok = ok and not bad
cmds.undo()
cnt, bad = check()
print("undo full -> full is", m._line_smooth_full(), "wrong", len(bad)); ok = ok and not m._line_smooth_full() and not bad
src0 = m._line_src_shape(shells[0])
for at, v in (("smoothLevel", 0), ("displaySmoothMesh", 0), ("smoothLevel", 3), ("displaySmoothMesh", 2)):
    cmds.setAttr(src0 + "." + at, v)
    cnt, bad = check()
    print("source %s=%d: wrong %d %s" % (at, v, len(bad), bad[:2])); ok = ok and not bad
print("RESULT", "PASS" if ok else "FAIL")
