# -*- coding: utf-8 -*-
"""v0.1.68: 殻の線（スクリーン輪郭・フレネル）の毎フレームの計算のうち、要らない物を素通しにする。
シーン: 法線を編集（ロック）した球 ballL・ハードエッジの箱 boxH・全部なめらかな筒 cylS（クラスターで動く）。
  - 作った直後: スクリーン輪郭の太さの変形は素通し、ロック解除は ballL だけ、全辺なめらかは boxH だけ動く。
    フレネルの太さの変形（0.001 の押し出し）は動いたまま
  - 素通しにした線の頂点・面ごとの法線が、全部動かしたときと同じ（フレーム 1・10）
  - 作った線は Ctrl+Z 1 回で消える・Redo
  - 筒の元の法線を後から編集（ロック）→「再取得」でロック解除が動く
  - 前の版の線（全部動いている）を開いてツールを開くと素通しになる・Ctrl+Z 1 回で戻る
"""
import os
import sys
import time
import traceback

import maya.cmds as cmds
import maya.utils
import maya.OpenMayaUI as omui
import maya.api.OpenMaya as om2
from PySide2 import QtCore, QtWidgets
from shiboken2 import wrapInstance

OUT = os.environ["SF_GUI_OUT"]
REPO = os.environ["SF_REPO"]
os.makedirs(OUT, exist_ok=True)
LOG_PATH = os.path.join(OUT, "log.txt")
RESULTS = []
STATE = {"finished": False}


def log(msg):
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    log("%s %s %s" % ("OK" if ok else "NG", name, detail))


def M():
    return STATE["m"]


def lines():
    m = M()
    return sorted(t for t in cmds.ls(type="transform", long=True) or []
                  if cmds.attributeQuery(m.TAG, node=t, exists=True))


def short(n):
    return n.split("|")[-1]


def states(ln):
    """{'defm': state, 'polyNormalPerVertex': state, 'polySoftEdge': state}"""
    m = M()
    out = {}
    d = m._line_deformer(ln)
    if d:
        out["defm"] = cmds.getAttr(d + ".nodeState")
    for n in m._geo_nrm_nodes(ln):
        out[cmds.nodeType(n)] = cmds.getAttr(n + ".nodeState")
    return out


def snap():
    out = {}
    for ln in lines():
        sh = M()._mesh_shape_of(ln)
        sl = om2.MSelectionList()
        sl.add(sh)
        d = sl.getDagPath(0)
        it = om2.MItMeshFaceVertex(d)
        ns = []
        while not it.isDone():
            ns.append(om2.MVector(it.getNormal(om2.MSpace.kObject)))
            it.next()
        out[short(ln)] = (om2.MFnMesh(d).getPoints(om2.MSpace.kWorld), ns)
    return out


def diff(a, b):
    worst_p = worst_n = 0.0
    for k in a:
        pa, na = a[k]
        pb, nb = b[k]
        if len(pa) != len(pb) or len(na) != len(nb):
            return 999.0, 999.0
        worst_p = max([worst_p] + [pa[i].distanceTo(pb[i]) for i in range(len(pa))])
        worst_n = max([worst_n] + [(na[i] - nb[i]).length() for i in range(len(na))])
    return worst_p, worst_n


def all_nodes():
    m = M()
    out = []
    for ln in lines():
        d = m._line_deformer(ln)
        if d:
            out.append(d)
        out += m._geo_nrm_nodes(ln)
    return out


def s_setup():
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    import OG_Toonline_Manager as m
    STATE["m"] = m
    log("maya %s OG %s eval %s" % (cmds.about(version=True), m.__version__, cmds.evaluationManager(q=True, mode=True)))
    cmds.file(new=True, force=True)
    ball = cmds.polySphere(name="ballL", r=1, sx=24, sy=16)[0]
    cmds.move(-4, 0, 0, ball)
    cmds.polyNormalPerVertex(ball + ".vtx[0:40]", xyz=(0, 0, 1))     # 法線を編集（ロック）
    box = cmds.polyCube(name="boxH", w=2, h=2, d=2)[0]                # ハードエッジ
    cyl = cmds.polyCylinder(name="cylS", r=1, h=3, sx=20, sy=6)[0]
    cmds.move(4, 0, 0, cyl)
    cmds.polySoftEdge(cyl, a=180, ch=False)                           # 全部なめらか
    for n in (ball, box, cyl):
        c, h = cmds.cluster(n)
        cmds.setKeyframe(h, at="translateY", t=1, v=0)
        cmds.setKeyframe(h, at="translateY", t=10, v=2)
    cmds.currentTime(1)


def s_make():
    m = M()
    ui = m.show()
    STATE["ui"] = ui
    for chk in ("chk_scrn_fresnel", "chk_scrn_crease"):
        try:
            getattr(ui, chk).setChecked(False)
        except Exception:
            pass
    STATE["before"] = set(lines())
    for n in ("ballL", "boxH", "cylS"):
        cmds.select(n, r=True)
        ui.create_screen_outline()
    cmds.select("cylS", r=True)
    ui.create_fresnel_outline()
    cmds.select(clear=True)
    st = dict((short(l), states(l)) for l in lines())
    log("  states %s" % st)
    exp = {"ballL_screen": {"defm": 1, "polyNormalPerVertex": 0, "polySoftEdge": 1},
           "boxH_screen": {"defm": 1, "polyNormalPerVertex": 1, "polySoftEdge": 0},
           "cylS_screen": {"defm": 1, "polyNormalPerVertex": 1, "polySoftEdge": 1},
           "cylS_fresnel": {"defm": 0, "polyNormalPerVertex": 1, "polySoftEdge": 1}}
    bad = [(k, st.get(k), v) for k, v in exp.items() if st.get(k) != v]
    check("made: only the needed per-frame nodes run", not bad, str(bad))


def s_same():
    """素通しの線と、全部動かしたときで、形と面ごとの法線が同じ。"""
    for t in (1, 10):
        cmds.currentTime(t)
        a = snap()
        saved = [(n, cmds.getAttr(n + ".nodeState")) for n in all_nodes()]
        for n, _ in saved:
            cmds.setAttr(n + ".nodeState", 0)
        b = snap()
        for n, v in saved:
            cmds.setAttr(n + ".nodeState", v)
        wp, wn = diff(a, b)
        check("frame %d: same points and face-vertex normals as with every node running" % t,
              wp < 1e-6 and wn < 1e-4, "point %.6f normal %.6f" % (wp, wn))
    cmds.currentTime(1)


def s_undo_make():
    ui = STATE["ui"]
    STATE["before2"] = set(lines())
    cmds.select("boxH", r=True)
    ui.create_screen_outline()
    n1 = len(lines())
    cmds.undo()
    check("making a line: one Ctrl+Z removes it", set(lines()) == STATE["before2"], "%d -> %d" % (n1, len(lines())))
    cmds.redo()
    check("Redo brings it back", len(lines()) == n1)


def s_lock_later():
    """筒の元の法線を後から編集 →「再取得」でロック解除が動く。"""
    cmds.polyNormalPerVertex("cylS.vtx[0:10]", xyz=(0, 1, 0))
    ln = [l for l in lines() if short(l) == "cylS_screen"][0]
    before = states(ln).get("polyNormalPerVertex")
    STATE["ui"]._refresh_all()
    after = states(ln).get("polyNormalPerVertex")
    check("source normals locked later: Refresh runs the unlock again", before == 1 and after == 0,
          "%s -> %s" % (before, after))


def s_old_lines():
    """前の版の線（全部動いている）→ ツールを開くと素通し・Ctrl+Z 1 回で戻る。"""
    m = M()
    for n in all_nodes():
        cmds.setAttr(n + ".nodeState", 0)
    m._close_tool_windows()
    path = os.path.join(OUT, "trim_old.ma").replace("\\", "/")
    cmds.file(rename=path)
    cmds.file(save=True, type="mayaAscii", force=True)
    cmds.file(path, open=True, force=True, prompt=False)
    STATE["old_running"] = sum(1 for n in all_nodes() if cmds.getAttr(n + ".nodeState") == 0)


def s_old_lines2():
    m = M()
    STATE["ui"] = m.show()
    QtWidgets.QApplication.processEvents()
    run_after = sum(1 for n in all_nodes() if cmds.getAttr(n + ".nodeState") == 0)
    check("old lines: opening the tool bypasses the unneeded nodes", run_after < STATE["old_running"],
          "%d -> %d running" % (STATE["old_running"], run_after))
    log("  next undo: %s" % cmds.undoInfo(q=True, undoName=True))


def s_follow():
    """動く元に付いてくる（素通しにしても）。"""
    m = M()
    bad = []
    for t in (1, 10):
        cmds.currentTime(t)
        for ln in lines():
            src = m._line_src_shape(ln)
            sl = om2.MSelectionList()
            sl.add(m._mesh_shape_of(ln))
            sl.add(src)
            a = om2.MFnMesh(sl.getDagPath(0)).getPoints(om2.MSpace.kWorld)
            b = om2.MFnMesh(sl.getDagPath(1)).getPoints(om2.MSpace.kWorld)
            want = 0.001 if cmds.attributeQuery(m.FRES_TAG, node=ln, exists=True) else 0.0
            g = max(a[i].distanceTo(b[i]) for i in range(len(a)))
            if abs(g - want) > 1e-4:
                bad.append((short(ln), t, round(g, 5)))
    cmds.currentTime(1)
    check("lines follow their moving meshes", not bad, str(bad))


STEPS = [s_setup, s_make, s_same, s_follow, s_undo_make, s_lock_later, s_old_lines, s_old_lines2]


def finish():
    if STATE["finished"]:
        return
    STATE["finished"] = True
    ok = bool(RESULTS) and all(r for _, r in RESULTS)
    log("RESULT %s (%d/%d)" % ("PASS" if ok else "FAIL", sum(r for _, r in RESULTS), len(RESULTS)))
    cmds.scriptEditorInfo(writeHistory=False)
    cmds.quit(force=True)


def run(i=0):
    if i >= len(STEPS):
        QtCore.QTimer.singleShot(1500, finish)
        return
    step = STEPS[i]
    try:
        log("step %s" % step.__name__)
        step()
    except Exception:
        check("step %s raised" % step.__name__, False, traceback.format_exc().replace("\n", " | "))
    QtCore.QTimer.singleShot(2500, lambda: run(i + 1))


def start():
    cmds.scriptEditorInfo(historyFilename=os.path.join(OUT, "script_editor.txt"), writeHistory=True)
    wrapInstance(int(omui.MQtUtil.mainWindow()), QtWidgets.QWidget).setWindowState(
        QtCore.Qt.WindowMaximized | QtCore.Qt.WindowMinimized)
    QtCore.QTimer.singleShot(5 * 60 * 1000, finish)
    QtCore.QTimer.singleShot(20000, run)


maya.utils.executeDeferred(start)
