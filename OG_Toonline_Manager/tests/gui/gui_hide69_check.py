# -*- coding: utf-8 -*-
"""利用者の報告「toonOutlines_grp を非表示にすると Maya が固まる」の再現。
OG_SCENE のシーン（利用者のシーンのコピー。保存しない）を開き、ツールを開いたまま、ROOT を選んで hide（H キーと同じ）
→ 描画 → フレームを動かす → 表示に戻す。固まったら faulthandler が 60 秒ごとに Python のスタックを書く。
OG_EM=parallel/serial/off（評価モード）、OG_TOOL=0 でツールを開かない、OG_FRAMES=1 で非表示のまま再生。"""
import faulthandler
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
_FH = open(os.path.join(OUT, "faulthandler.txt"), "w")
faulthandler.enable(file=_FH, all_threads=True)
faulthandler.dump_traceback_later(60, repeat=True, file=_FH)


def log(msg):
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    log("%s %s %s" % ("OK" if ok else "NG", name, detail))


def s_setup():
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    import OG_Toonline_Manager as m
    STATE["m"] = m
    cmds.evaluationManager(mode=os.environ.get("OG_EM", "parallel"))
    t0 = time.time()
    cmds.file(SCENE, open=True, force=True, prompt=False, executeScriptNodes=False, ignoreVersion=True)
    log("maya %s OG %s (%s) eval %s, opened in %.1f s" % (
        cmds.about(version=True), m.__version__, os.path.dirname(m.__file__), cmds.evaluationManager(q=True, mode=True),
        time.time() - t0))
    try:
        log("  polyEdgeToCurve globally serialized: %s" % cmds.evaluationManager(
            "polyEdgeToCurve", q=True, nodeTypeGloballySerialize=True))
    except Exception as e:
        log("  guard query failed: %s" % e)


def s_tool():
    m = STATE["m"]
    if os.environ.get("OG_TOOL", "1") == "1":
        t0 = time.time()
        STATE["ui"] = m.show()
        QtWidgets.QApplication.processEvents()
        log("  tool opened in %.1f s" % (time.time() - t0))
    else:
        m.boot()        # Maya の起動時（userSetup.py）と同じ準備だけ。ツールの画面は開かない
        log("  boot() only (tool window closed)")
    cmds.currentTime(5)
    cmds.refresh(force=True)


def s_hide():
    m = STATE["m"]
    t0 = time.time()
    cmds.select(m.ROOT, r=True)
    QtWidgets.QApplication.processEvents()
    cmds.flushIdleQueue()
    QtWidgets.QApplication.processEvents()
    log("  select %s + idle (selection jobs) %.2f s" % (m.ROOT, time.time() - t0))
    log("  hiding %s ..." % m.ROOT)
    t0 = time.time()
    import maya.mel as mel
    mel.eval("HideSelectedObjects")     # アウトライナーで H と同じ
    log("  hide returned in %.2f s" % (time.time() - t0))
    t0 = time.time()
    cmds.refresh(force=True)
    log("  first refresh after hide %.2f s" % (time.time() - t0))
    t0 = time.time()
    QtWidgets.QApplication.processEvents()
    cmds.flushIdleQueue()
    QtWidgets.QApplication.processEvents()
    log("  idle after hide %.2f s" % (time.time() - t0))
    check("hide + refresh did not hang", True)


def s_frames():
    if os.environ.get("OG_FRAMES", "1") != "1":
        return
    t0 = time.time()
    for f in range(6, 16):
        cmds.currentTime(f)
        cmds.refresh(force=True)
    log("  10 frames while hidden: %.2f s" % (time.time() - t0))
    check("frames while hidden", True)


def s_show():
    m = STATE["m"]
    t0 = time.time()
    cmds.showHidden(m.ROOT)
    cmds.refresh(force=True)
    log("  show + refresh %.2f s" % (time.time() - t0))
    t0 = time.time()
    for f in range(16, 21):
        cmds.currentTime(f)
        cmds.refresh(force=True)
    log("  5 frames shown: %.2f s" % (time.time() - t0))
    check("show again", True)


STEPS = [s_setup, s_tool, s_hide, s_frames, s_show]


def finish():
    if STATE["finished"]:
        return
    STATE["finished"] = True
    ok = bool(RESULTS) and all(r for _, r in RESULTS)
    log("RESULT %s (%d/%d)" % ("PASS" if ok else "FAIL", sum(r for _, r in RESULTS), len(RESULTS)))
    faulthandler.cancel_dump_traceback_later()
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
