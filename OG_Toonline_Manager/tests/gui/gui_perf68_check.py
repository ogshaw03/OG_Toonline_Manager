# -*- coding: utf-8 -*-
"""重さの測定: 利用者のシーン（OG_SCENE、保存しない）を開いてツールを開き（前の版の線の切り替え・素通しを入れる）、
線の元のメッシュ全部にクラスターを付けて動かし（毎フレーム変形）、ビューポートを描きながら 1 フレームの時間を測る。
  OG_GUARD: global（v0.1.66〜の作り）/ serial / untrusted / none（polyEdgeToCurve の評価の指定）
  OG_EM: 評価マネージャーのモード（parallel / off）
起動: run_gui.ps1 -name perf68 ...（Maya 2023 は MAYA_VP2_DEVICE_OVERRIDE=VirtualDeviceDx11）"""
import os
import sys
import time
import traceback

import maya.cmds as cmds
import maya.utils
import maya.OpenMayaUI as omui
from PySide2 import QtCore, QtWidgets
from shiboken2 import wrapInstance

OUT = os.environ["SF_GUI_OUT"]
REPO = os.environ["SF_REPO"]
SCENE = os.environ["OG_SCENE"]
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


def apply_guard():
    g = os.environ.get("OG_GUARD", "global")
    flags = {"global": "nodeTypeGloballySerialize", "serial": "nodeTypeSerialize", "untrusted": "nodeTypeUntrusted"}
    for f in flags.values():
        try:
            cmds.evaluationManager("polyEdgeToCurve", **{f: False})
        except Exception:
            pass
    if g in flags:
        cmds.evaluationManager("polyEdgeToCurve", **{flags[g]: True})
    log("  guard %s" % g)


SMOOTH_ATTRS = ("displaySmoothMesh", "smoothLevel", "smoothDrawType", "useSmoothPreviewForRender",
                "renderSmoothLevel", "continuity", "smoothUVs", "propagateEdgeHardness", "keepBorder",
                "keepHardEdge", "keepMapBorders", "boundaryRule", "osdVertBoundary", "osdFvarBoundary",
                "osdFvarPropagateCorners", "osdSmoothTriangles", "osdCreaseMethod", "osdIndependentUVChannels")


def make_helper(src, name):
    """元のメッシュの形を写した隠しメッシュ（スムースメッシュプレビューの設定もつなぐ）。"""
    tr = cmds.createNode("transform", name=name)
    sh = cmds.createNode("mesh", name=name + "Shape", parent=tr)
    cmds.setAttr(sh + ".intermediateObject", 1)
    cmds.connectAttr(src + ".outMesh", sh + ".inMesh", f=True)
    for a in SMOOTH_ATTRS:
        if cmds.attributeQuery(a, node=src, exists=True) and cmds.attributeQuery(a, node=sh, exists=True):
            try:
                cmds.connectAttr(src + "." + a, sh + "." + a, f=True)
            except Exception:
                pass
    return sh


def rewire_helpers(mode):
    """polyEdgeToCurve の inputSmoothPolymesh を、元の outSmoothMesh から隠しメッシュの outSmoothMesh へ。
    mode: source（元 1 つにつき 1 つ）/ tube（中心線 1 本につき 1 つ）"""
    made = {}
    n = 0
    for pe in cmds.ls(type="polyEdgeToCurve") or []:
        src = (cmds.listConnections(pe + ".inputSmoothPolymesh", s=True, d=False, sh=True) or [None])[0]
        if not src or cmds.nodeType(src) != "mesh":
            continue
        key = src if mode == "source" else pe
        if key not in made:
            made[key] = make_helper(src, "OG_smoothHelper%d" % len(made))
        cmds.connectAttr(made[key] + ".outSmoothMesh", pe + ".inputSmoothPolymesh", f=True)
        n += 1
    log("  helpers (%s): %d helper meshes for %d curves" % (mode, len(made), n))


def s_setup():
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    import OG_Toonline_Manager as m
    STATE["m"] = m
    cmds.evaluationManager(mode=os.environ.get("OG_EM", "parallel"))
    t0 = time.time()
    cmds.file(SCENE, open=True, force=True, prompt=False, executeScriptNodes=False, ignoreVersion=True)
    log("maya %s OG %s eval %s vp2 %s, opened in %.1f s" % (
        cmds.about(version=True), m.__version__, cmds.evaluationManager(q=True, mode=True),
        os.environ.get("MAYA_VP2_DEVICE_OVERRIDE"), time.time() - t0))


def s_tool():
    m = STATE["m"]
    t0 = time.time()
    m.show()
    QtWidgets.QApplication.processEvents()
    log("  tool opened in %.1f s" % (time.time() - t0))
    m._close_tool_windows()
    apply_guard()
    ls_all = [t for t in cmds.ls(type="transform", long=True) or [] if cmds.attributeQuery(m.TAG, node=t, exists=True)]
    lsm = os.environ.get("OG_LINE_SMOOTH", "")
    if lsm:
        n = 0
        for ln in ls_all:
            if not (cmds.attributeQuery(m.SCRN_TAG, node=ln, exists=True) or cmds.attributeQuery(m.FRES_TAG, node=ln, exists=True)):
                continue
            sh = m._mesh_shape_of(ln)
            src = m._line_src_shape(ln)
            sv = (cmds.getAttr(src + ".displaySmoothMesh"), cmds.getAttr(src + ".smoothLevel"))
            attrs = ("smoothLevel",) if lsm == "keepdisp" else ("displaySmoothMesh", "smoothLevel")
            for a in attrs:
                for p_ in cmds.listConnections(sh + "." + a, s=True, d=False, p=True) or []:
                    cmds.disconnectAttr(p_, sh + "." + a)
            if lsm == "off":
                cmds.setAttr(sh + ".displaySmoothMesh", 0)
            elif lsm == "static":           # 元と同じ値を、つながずに入れる
                cmds.setAttr(sh + ".displaySmoothMesh", sv[0])
                cmds.setAttr(sh + ".smoothLevel", sv[1])
            elif lsm == "keepdisp":         # 表示はつないだまま、段数だけ値で min(元, 1)
                cmds.setAttr(sh + ".smoothLevel", min(sv[1], 1))
            else:
                cmds.setAttr(sh + ".smoothLevel", int(lsm))
            n += 1
        sh0 = m._mesh_shape_of([l for l in ls_all if not cmds.attributeQuery(m.EDGE_TAG, node=l, exists=True)][0])
        log("  line smooth preview -> %s on %d lines (first: display %s level %s)" % (
            lsm, n, cmds.getAttr(sh0 + ".displaySmoothMesh"), cmds.getAttr(sh0 + ".smoothLevel")))
    if os.environ.get("OG_HIDE") == "1":
        cmds.setAttr(m.ROOT + ".visibility", 0)
        log("  lines hidden")
    hv = os.environ.get("OG_HELPER", "")
    if hv:
        rewire_helpers(hv)
    d = os.environ.get("OG_DEL", "")
    if d:
        ls = [t for t in cmds.ls(type="transform", long=True) or [] if cmds.attributeQuery(m.TAG, node=t, exists=True)]
        if d == "tubes":
            ls = [t for t in ls if cmds.attributeQuery(m.EDGE_TAG, node=t, exists=True)]
        STATE["srcs"] = sorted(set(s for s in (m._line_source_mesh(l) for l in ls) if s))
        cmds.delete(ls)
        log("  deleted %d lines (%s)" % (len(ls), d))


def s_deform():
    m = STATE["m"]
    lines = [t for t in cmds.ls(type="transform", long=True) or [] if cmds.attributeQuery(m.TAG, node=t, exists=True)]
    srcs = sorted(set(s for s in (m._line_source_mesh(l) for l in lines) if s) | set(STATE.get("srcs", [])))
    for s in srcs:
        c, h = cmds.cluster(s)
        cmds.setKeyframe(h, at="translateY", t=1, v=0)
        cmds.setKeyframe(h, at="translateY", t=61, v=1)
    cmds.playbackOptions(minTime=1, maxTime=61)
    pan = [p for p in cmds.getPanel(type="modelPanel")
           if "persp" in (cmds.modelEditor(p, q=True, camera=True) or "")][0]
    cmds.modelEditor(pan, e=True, displayAppearance="smoothShaded", displayTextures=True)
    cmds.viewFit("persp", all=True)
    log("  %d lines, %d sources deform" % (len(lines), len(srcs)))
    cmds.currentTime(1)
    cmds.refresh(force=True)


def _measure(label):
    res = []
    for rep in range(3):
        cmds.currentTime(0)
        cmds.refresh(force=True)
        t0 = time.time()
        for f in range(1, 31):
            cmds.currentTime(f)
            cmds.refresh(force=True)
        res.append((time.time() - t0) / 30 * 1000)
    log("  frame times (ms, with viewport)%s: %s" % (label, [round(x, 1) for x in res]))
    return res


def _kill_jobs(mark):
    n = 0
    for j in cmds.scriptJob(listJobs=True) or []:
        if mark in j:
            cmds.scriptJob(kill=int(j.split(":")[0]), force=True)
            n += 1
    return n


def s_measure():
    m = STATE["m"]
    lines = [t for t in cmds.ls(type="transform", long=True) or [] if cmds.attributeQuery(m.TAG, node=t, exists=True)]
    conn = sum(1 for l in lines if not cmds.attributeQuery(m.EDGE_TAG, node=l, exists=True)
               and cmds.listConnections(m._mesh_shape_of(l) + ".displaySmoothMesh", s=True, d=False))
    js = [j for j in cmds.scriptJob(listJobs=True) or [] if "attributeChange" in j]
    log("  lines with connected smooth display: %d, attributeChange jobs: %d (smooth %d, curv %d)" % (
        conn, len(js), sum(1 for j in js if "_og_smooth_job_cb" in j), sum(1 for j in js if "_og_curv_job_cb" in j)))
    res = _measure("")
    if os.environ.get("OG_AB") == "1":
        shells = [l for l in lines if not cmds.attributeQuery(m.EDGE_TAG, node=l, exists=True)]
        for ln in shells:        # 前の版: 元の段数を線へ直接
            src = m._line_src_shape(ln)
            cmds.connectAttr(src + ".smoothLevel", m._mesh_shape_of(ln) + ".smoothLevel", f=True)
        _measure(" [B] old: connected to the source (2 levels)")
        m.ensure_smooth_caps(lines)
        _measure(" [A2] v0.1.69 default again")
        m.set_line_smooth_full(True)
        _measure(" [C] v0.1.69 full (2 levels by value)")
        m.set_line_smooth_full(False)
        cmds.setAttr(m.ROOT + ".visibility", 0)
        _measure(" [D] lines hidden")
        cmds.setAttr(m.ROOT + ".visibility", 1)
    if os.environ.get("OG_AB") == "2":
        shells = [l for l in lines if not cmds.attributeQuery(m.EDGE_TAG, node=l, exists=True)]
        for ln in shells:
            pl = m._mesh_shape_of(ln) + ".displaySmoothMesh"
            for p_ in cmds.listConnections(pl, s=True, d=False, p=True) or []:
                cmds.disconnectAttr(p_, pl)
            cmds.setAttr(pl, 0)
        _measure(" [E] line smoothing off (cage)")
        for ln in shells:
            m._ensure_smooth_link(ln)
        _measure(" [A2] v0.1.69 default again (1 level)")
    if os.environ.get("OG_JOBS_AB") == "1":
        log("  killed smooth jobs: %d" % _kill_jobs("_og_smooth_job_cb"))
        _measure(" without smooth jobs")
        log("  killed curv jobs: %d" % _kill_jobs("_og_curv_job_cb"))
        _measure(" without smooth and curv jobs")
    check("measured", True, "best %.1f ms/frame" % min(res))


def s_shot():
    """OG_SHOT=<名前>: 変形させずに、正面と斜めからプレイブラスト（線の見た目の比べ用）。"""
    tag = os.environ["OG_SHOT"]
    pan = [p for p in cmds.getPanel(type="modelPanel")
           if "persp" in (cmds.modelEditor(p, q=True, camera=True) or "")][0]
    cmds.modelEditor(pan, e=True, displayAppearance="smoothShaded", displayTextures=True, grid=False,
                     headsUpDisplay=False, joints=False, locators=False)
    for view, rot in (("front", (0, 0, 0)), ("q34", (-10, 35, 0))):
        cmds.setAttr("persp.rotate", *rot)
        cmds.viewFit("persp", all=True)
        cmds.playblast(startTime=1, endTime=1, format="image", compression="png",
                       filename=os.path.join(OUT, "%s_%s" % (tag, view)), widthHeight=(1600, 1600), percent=100,
                       viewer=False, offScreen=True, forceOverwrite=True, showOrnaments=False, editorPanelName=pan)
    check("shots", True)


STEPS = [s_setup, s_tool, s_shot] if os.environ.get("OG_SHOT") else [s_setup, s_tool, s_deform, s_measure]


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
    QtCore.QTimer.singleShot(3000, lambda: run(i + 1))


def start():
    cmds.scriptEditorInfo(historyFilename=os.path.join(OUT, "script_editor.txt"), writeHistory=True)
    wrapInstance(int(omui.MQtUtil.mainWindow()), QtWidgets.QWidget).setWindowState(
        QtCore.Qt.WindowMaximized | QtCore.Qt.WindowMinimized)
    QtCore.QTimer.singleShot(12 * 60 * 1000, finish)
    QtCore.QTimer.singleShot(20000, run)


maya.utils.executeDeferred(start)
