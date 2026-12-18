# -*- coding: utf-8 -*-
"""v0.1.60〜: 線を作ったあと Ctrl+Z 1 回で生成ごと戻るか（新しいグループに入るとき）。
  エッジライン・クリース線・スクリーン輪郭・背面法の線。作る手順と Undo の手順は別のステップにする（利用者と同じ）。
  Undo のあと Redo で戻るかも見る。"""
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


def tagged():
    m = STATE["m"]
    return sorted(t for t in cmds.ls(type="transform", long=True) or []
                  if cmds.attributeQuery(m.TAG, node=t, exists=True))


def nodes_now():
    return set(cmds.ls(long=True) or [])


def s_setup():
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    import OG_Toonline_Manager as m
    STATE["m"] = m
    log("maya %s OG %s" % (cmds.about(version=True), m.__version__))
    cmds.file(new=True, force=True)
    ui = m.show()
    for chk in ("chk_scrn_fresnel", "chk_scrn_crease"):
        try:
            getattr(ui, chk).setChecked(False)
        except Exception:
            pass
    STATE["ui"] = ui
    for i, n in enumerate(("boxA", "boxB", "boxC", "boxD")):
        cmds.polyCube(name=n)
        cmds.move(i * 3, 0, 0, n)
    cmds.select(clear=True)


def make(kind):
    def step():
        ui = STATE["ui"]
        STATE["before"] = (tagged(), nodes_now())
        if kind == "edge":
            cmds.select(["boxA.e[0]", "boxA.e[1]", "boxA.e[2]", "boxA.e[3]", "boxA.e[4]"], r=True)
            ui.create_edge_line()
        elif kind == "crease":
            cmds.select("boxB", r=True)
            ui.create_crease_lines()
        elif kind == "screen":
            cmds.select("boxC", r=True)
            ui.create_screen_outline()
        elif kind == "hull":
            cmds.select("boxD", r=True)
            ui.create_outlines()
        STATE["after"] = (tagged(), nodes_now())
        log("  %s: %d -> %d lines" % (kind, len(STATE["before"][0]), len(STATE["after"][0])))
        check("%s: lines made" % kind, len(STATE["after"][0]) > len(STATE["before"][0]))
    step.__name__ = "make_" + kind
    return step


def undo(kind):
    def step():
        cmds.undo()
        t, n = tagged(), nodes_now()
        b_t, b_n = STATE["before"]
        extra = sorted(n - b_n)
        check("%s: one Ctrl+Z removes the new lines" % kind, t == b_t, "%d left" % (len(t) - len(b_t)))
        check("%s: one Ctrl+Z leaves no new nodes" % kind, not extra, str(extra[:8]))
        cmds.redo()
        a_t = STATE["after"][0]
        check("%s: Redo brings them back" % kind, len(tagged()) == len(a_t), "%d / %d" % (len(tagged()), len(a_t)))
    step.__name__ = "undo_" + kind
    return step


def s_immediate():
    ui = STATE["ui"]
    cmds.polyCube(name="boxF")
    cmds.move(15, 0, 0, "boxF")
    b = tagged()
    cmds.select(["boxF.e[0]", "boxF.e[1]"], r=True)
    ui.create_edge_line()
    cmds.undo()
    c = tagged()
    check("immediate: one Ctrl+Z right after making removes the lines", c == b, "%d left" % (len(c) - len(b)))


def s_settle():
    log("  settle")


STEPS = [s_setup, s_settle, s_settle, s_settle, s_settle]
for _k in ("edge", "crease", "screen", "hull"):
    STEPS += [make(_k), undo(_k)]
STEPS += [s_immediate]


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
