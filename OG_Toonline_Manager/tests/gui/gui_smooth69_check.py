# -*- coding: utf-8 -*-
"""v0.1.69: 線のスムースメッシュプレビュー（既定は最大 1 段・「線を元と同じなめらかさで表示」で元と同じ）。
線の段数は clamp（元の段数, 全体の上限）でつなぐ。表示は元から直接つなぐ。
シーン: スムースメッシュプレビュー 2 段の球 ballS・3 段の箱 boxS・プレビューなしの筒 cylN。
  - 作った線の段数 = min(元, 1)、表示は元と同じ。最初の線の生成も Ctrl+Z 1 回で消える（上限のノードも残らない）
  - チェックを ON → 線の段数 = 元。Ctrl+Z 1 回で戻る。ON のまま作った線も元と同じ
  - 元の段数・表示を変えると線が付いてくる。その Ctrl+Z は 1 回で、線も戻る
  - 保存して開き直すと設定とチェックが戻る。ツールを開かなくても元の変更に付いてくる
  - 前の版の線（元の段数を直接つないでいる）→ ツールを開くと上限が入る・Ctrl+Z 1 回で戻る
  - 線を消して Ctrl+Z で戻しても付いてくる
"""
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


def M():
    return STATE["m"]


def lines():
    m = M()
    return sorted(t for t in cmds.ls(type="transform", long=True) or []
                  if cmds.attributeQuery(m.TAG, node=t, exists=True))


def short(n):
    return n.split("|")[-1]


def lv(ln):
    """(線の段数, 元の段数, 線の表示, 元の表示, 上限のノードがあるか)"""
    m = M()
    src = m._line_src_shape(ln)
    sh = m._mesh_shape_of(ln)
    return (cmds.getAttr(sh + ".smoothLevel"), cmds.getAttr(src + ".smoothLevel"),
            cmds.getAttr(sh + ".displaySmoothMesh"), cmds.getAttr(src + ".displaySmoothMesh"),
            bool(m._smooth_cap_node(ln)))


def wrong(full):
    bad = []
    for ln in lines():
        a, b, c, d, capped = lv(ln)
        want = b if full else min(b, 1)
        if a != want or c != d or not capped:
            bad.append((short(ln), a, b, c, d, capped))
    return bad


def connected():
    """前の版のつなぎ方（元の段数 → 線の段数を直接）の線。"""
    m = M()
    out = []
    for l in lines():
        src = m._line_src_shape(l)
        if cmds.isConnected(src + ".smoothLevel", m._mesh_shape_of(l) + ".smoothLevel"):
            out.append(short(l))
    return out


def caps():
    return [n for n in cmds.ls(type=("clamp", "condition")) or []
            if cmds.attributeQuery(M().SMOOTH_CAP_MARK, node=n, exists=True)]


def s_setup():
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    import OG_Toonline_Manager as m
    STATE["m"] = m
    log("maya %s OG %s eval %s" % (cmds.about(version=True), m.__version__, cmds.evaluationManager(q=True, mode=True)))
    cmds.file(new=True, force=True)
    ball = cmds.polySphere(name="ballS", r=1, sx=16, sy=12)[0]
    cmds.move(-4, 0, 0, ball)
    box = cmds.polyCube(name="boxS", w=2, h=2, d=2)[0]
    cyl = cmds.polyCylinder(name="cylN", r=1, h=3, sx=16, sy=4)[0]
    cmds.move(4, 0, 0, cyl)
    for n, l in ((ball, 2), (box, 3)):
        sh = cmds.listRelatives(n, shapes=True, f=True)[0]
        cmds.setAttr(sh + ".displaySmoothMesh", 2)
        cmds.setAttr(sh + ".smoothLevel", l)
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
    check("checkbox is OFF by default", not ui.chk_line_smooth.isChecked())
    cmds.select("ballS", r=True)
    ui.create_screen_outline()
    n1 = len(lines())
    cmds.undo()
    check("first line: one Ctrl+Z removes it with its cap nodes", n1 == 1 and not lines() and not caps(),
          "lines %d->%d caps %d" % (n1, len(lines()), len(caps())))
    cmds.redo()
    for n in ("boxS", "cylN"):
        cmds.select(n, r=True)
        ui.create_screen_outline()
    cmds.select("boxS", r=True)
    ui.create_outlines()
    cmds.select("cylN", r=True)
    ui.create_fresnel_outline()
    cmds.select(clear=True)
    log("  levels %s" % [(short(l), lv(l)) for l in lines()])
    bad = wrong(False)
    check("made lines: level = min(source, 1), display = source", not bad and len(lines()) == 5, str(bad))


def s_toggle():
    ui = STATE["ui"]
    ui.chk_line_smooth.setChecked(True)
    bad = wrong(True)
    check("checkbox ON: line level = source level", not bad, str(bad))
    cmds.undo()
    bad = wrong(False)
    check("one Ctrl+Z goes back to the light level", not bad and not M()._line_smooth_full(), str(bad))


def s_toggle2():
    ui = STATE["ui"]
    check("after Ctrl+Z the checkbox shows OFF", not ui.chk_line_smooth.isChecked())
    cmds.redo()
    check("Redo: full again", not wrong(True) and M()._line_smooth_full())


def s_toggle3():
    check("after Redo the checkbox shows ON", STATE["ui"].chk_line_smooth.isChecked())


def s_src1():
    """元を変える（ジョブはアイドルで走るので、測るのは次の手順）。"""
    cmds.setAttr("ballSShape.smoothLevel", 1)
    cmds.setAttr("boxSShape.displaySmoothMesh", 0)
    STATE["undo_name"] = cmds.undoInfo(q=True, undoName=True)


def s_src2():
    bad = wrong(True)
    check("changing the source level/display: lines follow", not bad, str(bad))
    check("nothing else is added to the undo queue", cmds.undoInfo(q=True, undoName=True) == STATE["undo_name"],
          "%s / %s" % (STATE["undo_name"], cmds.undoInfo(q=True, undoName=True)))
    cmds.undo()     # boxS の表示を戻す
    STATE["after_undo"] = cmds.getAttr("boxSShape.displaySmoothMesh")


def s_src3():
    bad = wrong(True)
    check("one Ctrl+Z of the source change: source and line go back", STATE["after_undo"] == 2 and not bad, str(bad))
    cmds.setAttr("ballSShape.smoothLevel", 2)
    cmds.select("ballS", r=True)
    STATE["ui"].create_screen_outline()
    cmds.select(clear=True)
    check("made while ON: level = source", not wrong(True))


def s_save():
    m = M()
    STATE["ui"].close()     # ふだんの閉じ方（× / Esc）。_close_tool_windows は更新前の片付けでシーンのジョブも消す
    QtWidgets.QApplication.processEvents()
    path = os.path.join(OUT, "smooth69.ma").replace("\\", "/")
    cmds.file(rename=path)
    cmds.file(save=True, type="mayaAscii", force=True)
    cmds.file(new=True, force=True)
    cmds.file(path, open=True, force=True, prompt=False)


def s_save1():
    """開き直した直後（ツールは開かない）に元を変える。"""
    check("reopened: setting kept, lines as saved", M()._line_smooth_full() and not wrong(True))
    cmds.setAttr("ballSShape.smoothLevel", 3)


def s_save2():
    bad = wrong(True)
    check("reopened without the tool: lines follow the source", not bad, str(bad))
    cmds.setAttr("ballSShape.smoothLevel", 2)
    m = M()
    ui = m.show()
    STATE["ui"] = ui
    QtWidgets.QApplication.processEvents()
    check("checkbox comes back ON", ui.chk_line_smooth.isChecked())
    ui.chk_line_smooth.setChecked(False)
    check("checkbox OFF again: light", not wrong(False))


def s_old():
    """前の版の線: 上限のノードを消して元の段数を線へ直接つなぐ → 保存して開き直す。"""
    m = M()
    STATE["ui"].close()     # ふだんの閉じ方（× / Esc）。_close_tool_windows は更新前の片付けでシーンのジョブも消す
    QtWidgets.QApplication.processEvents()
    for ln in lines():
        src = m._line_src_shape(ln)
        cl = m._smooth_cap_node(ln)
        if cl:
            cmds.delete(cl)
        cmds.connectAttr(src + ".smoothLevel", m._mesh_shape_of(ln) + ".smoothLevel", f=True)
    cmds.delete(caps())
    cmds.deleteAttr(m.ROOT + "." + m.ROOT_SMOOTH_FULL)
    cmds.deleteAttr(m.ROOT + "." + m.SMOOTH_DRV_LINK)
    path = os.path.join(OUT, "smooth69_old.ma").replace("\\", "/")
    cmds.file(rename=path)
    cmds.file(save=True, type="mayaAscii", force=True)
    cmds.file(new=True, force=True)
    cmds.file(path, open=True, force=True, prompt=False)
    STATE["old_conn"] = connected()


def s_old2():
    m = M()
    check("old lines before opening the tool: connected directly (as before)", len(STATE["old_conn"]) == 6, str(STATE["old_conn"]))
    STATE["ui"] = m.show()
    QtWidgets.QApplication.processEvents()
    bad = wrong(False)
    check("old lines: opening the tool caps them", not bad, str(bad))
    log("  next undo: %s" % cmds.undoInfo(q=True, undoName=True))
    cmds.undo()
    check("one Ctrl+Z puts the old connections back", len(connected()) == 6, str(connected()))
    cmds.redo()
    check("Redo caps again", not wrong(False))


def s_delete():
    m = M()
    ln = [l for l in lines() if short(l) == "cylN_screen"][0]
    n0 = len(lines())
    ui = STATE["ui"]
    ui.tree.clearSelection()
    it = QtWidgets.QTreeWidgetItemIterator(ui.tree)
    while it.value():
        n = it.value().data(0, QtCore.Qt.UserRole)
        if n and cmds.objExists(n) and cmds.ls(n, long=True)[0] == ln:
            it.value().setSelected(True)
        it += 1
    ui.delete_selected()
    STATE["n_del"] = len(lines())
    cmds.undo()
    check("delete and Ctrl+Z: line back", STATE["n_del"] == n0 - 1 and len(lines()) == n0, "%d %d" % (n0, STATE["n_del"]))
    cmds.setAttr("cylNShape.displaySmoothMesh", 2)


def s_delete2():
    bad = wrong(False)
    check("the restored line still follows the source", not bad, str(bad))


STEPS = [s_setup, s_make, s_toggle, s_toggle2, s_toggle3, s_src1, s_src2, s_src3, s_save, s_save1, s_save2, s_old, s_old2,
         s_delete, s_delete2]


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
