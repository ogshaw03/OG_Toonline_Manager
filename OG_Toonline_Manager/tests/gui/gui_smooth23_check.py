# -*- coding: utf-8 -*-
"""切り分け（v0.1.66〜）: GUI の Maya 2023 で、スキン＋スムースメッシュプレビュー ON の曲がる箱にエッジ線
（polyToCurve → circle → extrude → nurbsToPoly）があると、フレームを変えたときに固まるか。
  OG_NOTOOL=1: ツールを使わず Maya の機能だけで作る（OG_CONFORM=0 で中心線をなめらかな形に沿わせない）
  OG_EM: 評価マネージャーのモード（off / parallel）。検証用 Maya の環境設定に残るので必ず指定する
  OG_GUARD: global（今の作り）/ serial / untrusted / none（polyEdgeToCurve の評価の指定）
※ 固まると Maya が外から終了できなくなることがある（1.7GB 残る）。むやみに流さない。"""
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
    log("  guard %s: %s" % (g, dict((k, cmds.evaluationManager("polyEdgeToCurve", q=True, **{v: True}))
                                     for k, v in flags.items())))


def s_setup():
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    import OG_Toonline_Manager as m
    STATE["m"] = m
    if os.environ.get("OG_EM"):
        cmds.evaluationManager(mode=os.environ["OG_EM"])
    apply_guard()
    log("maya %s OG %s eval %s vp2 %s" % (cmds.about(version=True), m.__version__,
                                         cmds.evaluationManager(q=True, mode=True), os.environ.get("MAYA_VP2_DEVICE_OVERRIDE")))
    cmds.file(new=True, force=True)
    cmds.playbackOptions(minTime=1, maxTime=12)
    box = cmds.polyCube(name="boxB", w=2, h=4, d=2, sx=1, sy=4, sz=1)[0]
    cmds.move(8, 2, 0, box)
    cmds.select(clear=True)
    cmds.joint(name="k1", p=(8, 0, 0)); cmds.joint(name="k2", p=(8, 2, 0)); cmds.joint(name="k3", p=(8, 4, 0))
    cmds.skinCluster(["k1", "k2", "k3"], box, toSelectedBones=True, maximumInfluences=2)
    cmds.setKeyframe("k2", at="rotateX", t=1, v=0); cmds.setKeyframe("k2", at="rotateX", t=10, v=40)
    cmds.setKeyframe("k1", at="translateZ", t=1, v=0); cmds.setKeyframe("k1", at="translateZ", t=10, v=5)
    sh = cmds.listRelatives(box, shapes=True)[0]
    cmds.setAttr(sh + ".displaySmoothMesh", 2)
    cmds.setAttr(sh + ".smoothLevel", 2)
    cmds.currentTime(1)


def s_make():
    m = STATE["m"]
    if os.environ.get("OG_NOTOOL") == "1":
        for comps in (["boxB.e[10]", "boxB.e[12]", "boxB.e[14]", "boxB.e[16]"], ["boxB.e[0]"], ["boxB.e[4]"]):
            cmds.select(comps, r=True)
            curve = cmds.polyToCurve(form=2, degree=1, ch=True)[0]
            if os.environ.get("OG_CONFORM") == "0":
                pe = cmds.listConnections(cmds.listRelatives(curve, shapes=True)[0] + ".create", s=True, d=False)[0]
                cmds.setAttr(pe + ".conformToSmoothMeshPreview", 0)
            cx = cmds.circle(radius=0.01, normal=(0, 1, 0), ch=True)[0]
            surf = cmds.extrude(cx, curve, et=2, fixedPath=True, useComponentPivot=1, useProfileNormal=True,
                                reverseSurfaceIfPathReversed=True, ch=True)[0]
            cmds.nurbsToPoly(surf, ch=True, polygonType=1, format=2, uType=3, uNumber=1, vType=3, vNumber=1)
        log("  pure maya tubes made")
    else:
        ui = m.show()
        cmds.select("boxB", r=True)
        ui.create_crease_lines()
        cmds.select(["boxB.e[0]", "boxB.e[4]"], r=True)
        ui.create_edge_line()
        log("  tool lines made")
    apply_guard()      # ツールが読み込み時に入れる指定を、選んだ指定に戻す
    cmds.select(clear=True)


def s_frames():
    for t in (1, 5, 10, 3, 8, 12):
        log("  time %d ..." % t)
        cmds.currentTime(t)
        cmds.refresh(force=True)
        log("  time %d done" % t)
    check("frames change without hanging", True)


STEPS = [s_setup, s_make, s_frames]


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
    QtCore.QTimer.singleShot(4 * 60 * 1000, finish)
    QtCore.QTimer.singleShot(20000, run)


maya.utils.executeDeferred(start)
