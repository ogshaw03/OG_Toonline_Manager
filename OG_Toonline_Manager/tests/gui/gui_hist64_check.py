# -*- coding: utf-8 -*-
"""v0.1.64〜: ヒストリーを消して元のメッシュに付いてこなくなった線を、ツールを開いたときに直す。
シーン: スキンした筒 armA（j2 が曲がる・親 armGrp が動く）にスクリーン輪郭・背面法・フレネル、
        スキンした箱 boxB（k2 が曲がる・k1 が動く。OG_SMOOTH=1 ならスムースメッシュプレビュー ON）にクリース線・エッジ線。
OG_PART=main（REPO=現行）:
  A ライングループを選んでヒストリー削除（フレーム 5）→ フレーム 8 でツールを開く → 全部直る・Ctrl+Z 1 回で戻る・Redo・
    フレーム 1/10 で元に重なる・太さ・曲率の重み・チューブがどのフレームでも潰れない
  B 元の手がかり（ogSourceMesh/ogSourceEdges）を消した線（v0.1.63 までの線）→ 追従の行列・頂点の突き合わせで直る・
    線を消すと向きのノードも消える
  C シーン全体のヒストリー削除 → 直る
  D 元の箱を消した → 直せない線を知らせる・2 回目は知らせない
  E 壊れていないシーンでツールを開いても何も変えない
OG_PART=save_old（REPO=前の版のコピー）: 同じシーンに前の版で線を作って保存。
OG_PART=open_old（REPO=現行）: それを開いて、前の版のチューブの切り替え・ヒストリー削除 → ツールを開く → 直る。
起動: run_gui.ps1 -name hist64 ...（Maya 2023 は MAYA_VP2_DEVICE_OVERRIDE=VirtualDeviceDx11 で）。
"""
import os
import sys
import time
import json
import traceback

import maya.cmds as cmds
import maya.utils
import maya.OpenMayaUI as omui
import maya.api.OpenMaya as om2
from PySide2 import QtCore, QtWidgets
from shiboken2 import wrapInstance

OUT = os.environ["SF_GUI_OUT"]
REPO = os.environ["SF_REPO"]
PART = os.environ.get("OG_PART", "main")
SHARED = os.environ.get("OG_SHARED", OUT)
os.makedirs(OUT, exist_ok=True)
os.makedirs(SHARED, exist_ok=True)
LOG_PATH = os.path.join(OUT, "log.txt")
BASE = os.path.join(OUT, "hist_base.ma").replace("\\", "/")
OLD_BASE = os.path.join(SHARED, "hist_old_base.ma").replace("\\", "/")
OLD_REF = os.path.join(SHARED, "hist_old_ref.json")
RESULTS = []
STATE = {"finished": False, "warn": []}
W, H = 960, 540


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


def full(sn):
    r = [x for x in lines() if short(x) == sn]
    return r[0] if r else None


def bbox(n):
    return [round(v, 5) for v in cmds.exactWorldBoundingBox(n)]


def bb_diff(a, b):
    return max(abs(x - y) for x, y in zip(a, b))


def is_edge(ln):
    return cmds.attributeQuery(M().EDGE_TAG, node=ln, exists=True)


def reference():
    """線ごとの元・種類と、バウンディングボックス（フレーム 1・10）。"""
    m = M()
    ref = {}
    for ln in lines():
        src = m._line_source_mesh(ln)
        ref[short(ln)] = {"src": short(src) if src else None, "edge": bool(is_edge(ln))}
    for t in (1, 10):
        cmds.currentTime(t)
        for ln in lines():
            ref[short(ln)]["f%d" % t] = bbox(ln)
    cmds.currentTime(1)
    return ref


def wpts(shape):
    sl = om2.MSelectionList()
    sl.add(shape)
    return om2.MFnMesh(sl.getDagPath(0)).getPoints(om2.MSpace.kWorld)


def vertex_gap(ln, src):
    m = M()
    a = wpts(m._mesh_shape_of(ln))
    b = wpts(m._mesh_shape_of(cmds.ls(src, long=True)[0]))
    if len(a) != len(b):
        return None
    ds = [a[i].distanceTo(b[i]) for i in range(len(a))]
    return min(ds), max(ds)


def follow_ok(ref, tag, frames=(1, 10)):
    """殻の線: 頂点が元の頂点に重なる（背面法は太さ 0.5 だけ外）。チューブ: ref と同じバウンディングボックス。"""
    m = M()
    bad = []
    for sn, r in ref.items():
        ln = full(sn)
        if not ln:
            bad.append((sn, "gone"))
            continue
        for t in frames:
            cmds.currentTime(t)
            if r["edge"]:
                d = bb_diff(bbox(ln), r["f%d" % t])
                if d > 2e-3:
                    bad.append((sn, t, "bbox", round(d, 4)))
                continue
            g = vertex_gap(ln, r["src"])
            if g is None:
                bad.append((sn, t, "count"))
                continue
            want = 0.0 if (cmds.attributeQuery(m.SCRN_TAG, node=ln, exists=True)
                           or cmds.attributeQuery(m.FRES_TAG, node=ln, exists=True)) else 0.5
            if abs(g[0] - want) > 2e-3 or abs(g[1] - want) > 2e-3:
                bad.append((sn, t, "vtx", round(g[0], 4), round(g[1], 4)))
    cmds.currentTime(1)
    check("%s: every line follows its mesh (frames %s)" % (tag, list(frames)), not bad, str(bad[:6]))


def tube_radius(ln):
    m = M()
    sl = om2.MSelectionList()
    sl.add(m._mesh_shape_of(ln))
    sl.add(m._axis_curve_shape(ln))
    fm = om2.MFnMesh(sl.getDagPath(0))
    fc = om2.MFnNurbsCurve(sl.getDagPath(1))
    pts = fm.getPoints(om2.MSpace.kWorld)
    ds = []
    for i in range(0, len(pts), max(1, len(pts) // 24)):
        cp, _ = fc.closestPoint(pts[i], space=om2.MSpace.kWorld)
        ds.append(pts[i].distanceTo(cp))
    return min(ds), max(ds)


def tubes_round(tag, frames=(1, 3, 5, 8, 10, 12)):
    """エッジ線・クリース線が、どのフレームでも太さ（中心線からの半径 0.2）を保つ（途中で潰れない）。"""
    bad = []
    for ln in lines():
        if not is_edge(ln):
            continue
        for t in frames:
            cmds.currentTime(t)
            r = tube_radius(ln)
            if r[0] < 0.19 or r[1] > 0.21:
                bad.append((short(ln), t, round(r[0], 3), round(r[1], 3)))
    cmds.currentTime(1)
    check("%s: edge/crease tubes keep their thickness at every frame" % tag, not bad, str(bad[:6]))


def structure_ok(tag, ref):
    m = M()
    bad = []
    for sn, r in ref.items():
        ln = full(sn)
        if not ln:
            bad.append((sn, "gone"))
            continue
        if m._history_lost(ln):
            bad.append((sn, "still lost"))
            continue
        src = m._line_source_mesh(ln)
        if not src or short(src) != r["src"]:
            bad.append((sn, "src", src and short(src)))
        if not cmds.listConnections(ln + "." + m.SRC_LINK, s=True, d=False):
            bad.append((sn, "no link"))
        if r["edge"] and not (cmds.getAttr(ln + "." + m.SRC_EDGES)
                              if cmds.attributeQuery(m.SRC_EDGES, node=ln, exists=True) else ""):
            bad.append((sn, "no edges"))
        inter = [s for s in cmds.listRelatives(ln, shapes=True, f=True) or []
                 if cmds.getAttr(s + ".intermediateObject")]
        if len(inter) > 2:
            bad.append((sn, "intermediates", len(inter)))
        if cmds.attributeQuery(m.SCRN_TAG, node=ln, exists=True):
            sh = m._mesh_shape_of(ln)
            if m.SCRN_CSET not in (cmds.polyColorSet(sh, q=True, allColorSets=True) or []):
                bad.append((sn, "no color set"))
            if not m._geo_nrm_node(ln):
                bad.append((sn, "no geo normals"))
    check("%s: every line has its deformer from the source again" % tag, not bad, str(bad[:6]))
    orphan = [h for h in cmds.ls("textureDeformerHandle*", type="transform") or []
              if not cmds.listConnections(h, type="textureDeformer")]
    check("%s: no orphan deformer handles left" % tag, not orphan, str(orphan[:4]))


def lost_count():
    m = M()
    return sum(1 for ln in lines() if m._history_lost(ln))


def break_lines(frame=5, how="root"):
    cmds.currentTime(frame)
    if how == "root":
        cmds.select(M().ROOT, r=True)
        cmds.delete(ch=True)
    else:
        cmds.delete(all=True, constructionHistory=True)
    cmds.select(clear=True)
    cmds.currentTime(8)


# ------------------------------------------------------------------ scene
def build_scene():
    cmds.file(new=True, force=True)
    cmds.playbackOptions(minTime=1, maxTime=12, animationStartTime=1, animationEndTime=12)
    cmds.group(empty=True, name="armGrp")
    cyl = cmds.polyCylinder(name="armA", r=1, h=6, sx=16, sy=12)[0]
    cmds.parent(cyl, "armGrp")
    cmds.move(0, 3, 0, cyl, r=True)
    cmds.select(clear=True)
    cmds.joint(name="j1", p=(0, 0, 0))
    cmds.joint(name="j2", p=(0, 3, 0))
    cmds.joint(name="j3", p=(0, 6, 0))
    cmds.parent("j1", "armGrp")
    cmds.skinCluster(["j1", "j2", "j3"], cyl, toSelectedBones=True, maximumInfluences=2)
    cmds.setKeyframe("j2", at="rotateZ", t=1, v=0)
    cmds.setKeyframe("j2", at="rotateZ", t=10, v=60)
    cmds.setKeyframe("armGrp", at="translateX", t=1, v=0)
    cmds.setKeyframe("armGrp", at="translateX", t=10, v=4)
    box = cmds.polyCube(name="boxB", w=2, h=4, d=2, sx=1, sy=4, sz=1)[0]
    cmds.move(8, 2, 0, box)
    cmds.select(clear=True)
    cmds.joint(name="k1", p=(8, 0, 0))
    cmds.joint(name="k2", p=(8, 2, 0))
    cmds.joint(name="k3", p=(8, 4, 0))
    cmds.skinCluster(["k1", "k2", "k3"], box, toSelectedBones=True, maximumInfluences=2)
    cmds.setKeyframe("k2", at="rotateX", t=1, v=0)
    cmds.setKeyframe("k2", at="rotateX", t=10, v=40)
    cmds.setKeyframe("k1", at="translateZ", t=1, v=0)
    cmds.setKeyframe("k1", at="translateZ", t=10, v=5)
    if os.environ.get("OG_SMOOTH", "1") == "1":
        # 利用者のシーンと同じく、スムースメッシュプレビュー ON（3 キー）のまま線を作る
        sh = cmds.listRelatives(box, shapes=True)[0]
        cmds.setAttr(sh + ".displaySmoothMesh", 2)
        cmds.setAttr(sh + ".smoothLevel", 2)
    cmds.currentTime(1)


def make_lines(ui):
    for chk in ("chk_scrn_fresnel", "chk_scrn_crease"):
        try:
            getattr(ui, chk).setChecked(False)
        except Exception:
            pass
    cmds.select("armA", r=True); ui.create_screen_outline()
    cmds.select("armA", r=True); ui.create_outlines()
    cmds.select("armA", r=True); ui.create_fresnel_outline()
    cmds.select("boxB", r=True); ui.create_crease_lines()
    edges = cmds.ls(cmds.polyListComponentConversion("boxB.f[0]", toEdge=True), fl=True)
    cmds.select(edges[:2], r=True); ui.create_edge_line()
    cmds.select(clear=True)


def hook_warn():
    if STATE.get("hooked"):
        return
    orig = cmds.warning

    def _w(msg, *a, **k):
        STATE["warn"].append(msg)
        return orig(msg, *a, **k)
    cmds.warning = _w
    STATE["hooked"] = True


def setup_panel():
    pan = [p for p in cmds.getPanel(type="modelPanel")
           if "persp" in (cmds.modelEditor(p, q=True, camera=True) or "")][0]
    STATE["pan"] = pan
    cmds.modelEditor(pan, e=True, displayAppearance="smoothShaded", displayTextures=True, grid=False,
                     headsUpDisplay=False, displayLights="default", wireframeOnShaded=False,
                     joints=False, locators=False)
    cmds.displayPref(displayGradient=False)
    cmds.displayRGBColor("background", 1, 1, 1)
    cmds.setAttr("perspShape.nearClipPlane", 0.1)
    cmds.setAttr("persp.translate", 4, 6, 30)
    cmds.setAttr("persp.rotate", -5, 0, 0)


def white_meshes():
    if not cmds.objExists("og_white_SS"):
        ss = cmds.shadingNode("surfaceShader", asShader=True, name="og_white_SS")
        cmds.setAttr(ss + ".outColor", 1, 1, 1, type="double3")
        sg = cmds.sets(renderable=True, noSurfaceShader=True, empty=True, name="og_white_SG")
        cmds.connectAttr(ss + ".outColor", sg + ".surfaceShader")
    for n in ("armA", "boxB"):
        if cmds.objExists(n):
            cmds.sets(n, e=True, forceElement="og_white_SG")


def shot(tag, t=10):
    cmds.currentTime(t)
    cmds.playblast(startTime=t, endTime=t, format="image", compression="png",
                   filename=os.path.join(OUT, tag), widthHeight=(W, H), percent=100,
                   viewer=False, offScreen=True, forceOverwrite=True, showOrnaments=False,
                   editorPanelName=STATE["pan"])


def open_tool():
    m = M()
    try:
        m._close_tool_windows()
    except Exception:
        pass
    k = len(STATE["warn"])
    STATE["ui"] = m.show()
    QtWidgets.QApplication.processEvents()
    return list(STATE["warn"][k:])


def settle():
    log("  settle")


# ------------------------------------------------------------------ steps: main
def s_setup():
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    import OG_Toonline_Manager as m
    STATE["m"] = m
    log("maya %s OG %s file %s part %s eval %s" % (cmds.about(version=True), m.__version__, m.__file__, PART,
                                                   cmds.evaluationManager(q=True, mode=True)))
    hook_warn()
    setup_panel()


def s_make_base():
    m = M()
    build_scene()
    STATE["ui"] = m.show()
    make_lines(STATE["ui"])
    white_meshes()
    ls = lines()
    bad = []
    for ln in ls:
        if not (cmds.attributeQuery(m.SRC_LINK, node=ln, exists=True)
                and cmds.listConnections(ln + "." + m.SRC_LINK, s=True, d=False)):
            bad.append((short(ln), "link"))
        if is_edge(ln) and not (cmds.getAttr(ln + "." + m.SRC_EDGES)
                                if cmds.attributeQuery(m.SRC_EDGES, node=ln, exists=True) else ""):
            bad.append((short(ln), "edges"))
    check("new lines keep their source mesh (and edges for edge lines)", not bad and len(ls) >= 6,
          "%d lines %s" % (len(ls), bad))
    tubes_round("new")
    shot("base_f10")
    cmds.currentTime(1)
    cmds.file(rename=BASE)
    cmds.file(save=True, type="mayaAscii", force=True)


def s_A_break():
    m = M()
    m._close_tool_windows()
    cmds.file(BASE, open=True, force=True, prompt=False)
    STATE["n_lines"] = len(lines())
    STATE["ref"] = reference()
    follow_ok(STATE["ref"], "healthy")
    break_lines(5, "root")
    n = lost_count()
    check("A: deleting history on the line group cuts every line", n == STATE["n_lines"],
          "%d / %d" % (n, STATE["n_lines"]))
    shot("broken_f10")
    cmds.currentTime(8)


def s_A_open():
    m = M()
    w = open_tool()
    log("  warnings: %s" % w)
    check("A: opening the tool fixes every line", lost_count() == 0, "%d lost" % lost_count())
    msg = [x for x in w if u"つなぎ直しました" in x]
    check("A: tells how many lines were fixed", bool(msg) and (u"%d 本" % STATE["n_lines"]) in msg[0], str(msg[:1]))
    check("A: no repair errors", not m._REPAIR_ERRORS, str(m._REPAIR_ERRORS[:3]))
    check("A: current frame kept", cmds.currentTime(q=True) == 8, str(cmds.currentTime(q=True)))


def s_A_undo():
    cmds.undo()
    n = lost_count()
    check("A: one Ctrl+Z goes back to the cut lines", n == STATE["n_lines"], "%d lost" % n)
    cmds.redo()
    check("A: Redo fixes them again", lost_count() == 0, "%d lost" % lost_count())


def s_A_follow():
    follow_ok(STATE["ref"], "A")
    structure_ok("A", STATE["ref"])
    tubes_round("A")
    shot("fixed_f10")
    cmds.currentTime(8)


def s_A_thick():
    m = M()
    hull = full("armA_outline")
    c = m._ctrl_of(hull)
    d = m._line_deformer(hull)
    cmds.setAttr(c + ".thickness", 1.2)
    v = cmds.getAttr(d + ".offset")
    check("A: back-face line thickness drives the new deformer", abs(v - 1.2) < 1e-6, "offset %.4f" % v)
    e = [x for x in lines() if is_edge(x)][0]
    ce, de, circ = m._ctrl_of(e), m._line_deformer(e), m._line_circle_node(e)
    cmds.setAttr(ce + ".thickness", 1.0)
    o1, r1 = abs(cmds.getAttr(de + ".offset")), cmds.getAttr(circ + ".radius")
    cmds.setAttr(ce + ".thickness", 2.0)
    o2, r2 = abs(cmds.getAttr(de + ".offset")), cmds.getAttr(circ + ".radius")
    check("A: edge line thickness drives offset and tube radius", o2 > o1 * 1.9 and r2 > r1 * 1.9,
          "offset %.4f->%.4f radius %.4f->%.4f" % (o1, o2, r1, r2))
    cmds.setAttr(c + ".curvature", 3.0)
    QtWidgets.QApplication.processEvents()


def s_A_curv_check():
    m = M()
    hull = full("armA_outline")
    d = m._line_deformer(hull)
    n = cmds.polyEvaluate(hull, v=True)
    ws = cmds.getAttr(d + ".weightList[0].weights[0:%d]" % (n - 1)) or []
    spread = (max(ws) - min(ws)) if ws else 0
    check("A: curvature weights are written to the new deformer", len(ws) == n and spread > 1e-3,
          "%d weights spread %.4f" % (len(ws), spread))


def s_B():
    m = M()
    m._close_tool_windows()
    cmds.file(BASE, open=True, force=True, prompt=False)
    for ln in lines():
        for at in (m.SRC_LINK, m.SRC_EDGES):
            if cmds.attributeQuery(at, node=ln, exists=True):
                cmds.deleteAttr(ln + "." + at)
    STATE["ref"] = reference()
    break_lines(5, "root")
    t0 = time.time()
    w = open_tool()
    log("  B: open+repair %.2f s, warnings %s" % (time.time() - t0, w))
    check("B: lines without kept source are fixed too", lost_count() == 0, "%d lost" % lost_count())
    check("B: no repair errors", not m._REPAIR_ERRORS, str(m._REPAIR_ERRORS[:3]))


def s_B_follow():
    m = M()
    follow_ok(STATE["ref"], "B")
    structure_ok("B", STATE["ref"])
    tubes_round("B")
    e = [x for x in lines() if is_edge(x)][0]
    mine = list(m._tube_sign_nodes(e))
    mine += cmds.listConnections(m._line_circle_node(e) + ".normal", s=True, d=False) or []
    ui = STATE["ui"]
    ui.tree.clearSelection()
    it = QtWidgets.QTreeWidgetItemIterator(ui.tree)
    while it.value():
        n = it.value().data(0, QtCore.Qt.UserRole)
        if n and short(n) == short(e):
            it.value().setSelected(True)
            break
        it += 1
    ui.delete_selected()
    left = [n for n in mine if cmds.objExists(n)]
    check("B: deleting an edge line removes its profile/sign nodes too (%d nodes)" % len(mine),
          bool(mine) and not left and not cmds.objExists(e), str(left))


def s_C():
    m = M()
    m._close_tool_windows()
    cmds.file(BASE, open=True, force=True, prompt=False)
    ref0 = reference()
    break_lines(5, "all")
    pre = {}
    for t in (1, 10):
        for ln in lines():
            pre.setdefault(short(ln), {})[t] = bbox(ln)
    cmds.currentTime(8)
    w = open_tool()
    log("  C warnings: %s" % w)
    check("C: after deleting all history the lines are fixed", lost_count() == 0, "%d lost" % lost_count())
    ref = {}
    for ln in lines():
        sn = short(ln)
        ref[sn] = {"src": ref0[sn]["src"], "edge": ref0[sn]["edge"], "f1": pre[sn][1], "f10": pre[sn][10]}
    follow_ok(ref, "C")


def s_D():
    m = M()
    m._close_tool_windows()
    cmds.file(BASE, open=True, force=True, prompt=False)
    break_lines(5, "root")
    cmds.delete("boxB")
    w = open_tool()
    log("  D warnings: %s" % w)
    n_edge = sum(1 for ln in lines() if is_edge(ln))
    msg = [x for x in w if u"直せなかった線" in x]
    check("D: tells which lines could not be fixed", bool(msg) and (u"%d 本" % n_edge) in msg[0], str(msg[:1]))
    check("D: the arm lines are still fixed", all(not m._history_lost(ln) for ln in lines() if not is_edge(ln)))
    k = len(STATE["warn"])
    STATE["ui"].refresh_tree()
    again = [x for x in STATE["warn"][k:] if u"直せなかった線" in x]
    check("D: does not say it again on the next refresh", not again, str(again[:1]))


def s_E():
    M()._close_tool_windows()
    cmds.file(BASE, open=True, force=True, prompt=False)
    STATE["e_nodes"] = set(cmds.ls())


def s_E2():
    w = open_tool()
    new = sorted(x for x in set(cmds.ls()) - STATE["e_nodes"] if not x.startswith("defaultArnold"))
    check("E: opening the tool on a healthy scene fixes nothing", not [x for x in w if u"つなぎ直し" in x], str(w[:2]))
    check("E: and adds no nodes", not new, str(new[:6]))


# ------------------------------------------------------------------ old version
def s_old_save():
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    import OG_Toonline_Manager as m
    STATE["m"] = m
    log("maya %s OG %s part %s" % (cmds.about(version=True), m.__version__, PART))
    build_scene()
    make_lines(m.show())
    ref = reference()
    with open(OLD_REF, "w") as f:
        json.dump(ref, f)
    cmds.file(rename=OLD_BASE)
    cmds.file(save=True, type="mayaAscii", force=True)
    check("old: saved %d lines" % len(lines()), len(lines()) >= 6)


def s_old_migrate():
    m = M()
    cmds.file(OLD_BASE, open=True, force=True, prompt=False)
    flat = []
    for ln in lines():
        if is_edge(ln):
            for t in (1, 5, 10):
                cmds.currentTime(t)
                if tube_radius(ln)[0] < 0.19:
                    flat.append((short(ln), t))
    cmds.currentTime(1)
    log("  old tubes flat before opening the tool: %s" % flat)


def s_old_migrate2():
    m = M()
    tubes = [ln for ln in lines() if is_edge(ln)]

    def linked():
        return [ln for ln in tubes if m._tube_sign_node(ln)]
    n = m.fix_tube_profiles(lines())
    check("old: fixing the old tubes (what opening the tool does)", n == len(tubes) == len(linked()),
          "%d fixed %d / %d" % (n, len(linked()), len(tubes)))
    cmds.undo()
    check("old: one Ctrl+Z undoes it", not linked(), "%d" % len(linked()))
    cmds.redo()
    check("old: Redo again", len(linked()) == len(tubes), "%d" % len(linked()))
    open_tool()
    tubes_round("old migrated")


def s_old_open():
    m = M()
    m._close_tool_windows()
    cmds.file(OLD_BASE, open=True, force=True, prompt=False)
    STATE["n_lines"] = len(lines())
    m.fix_tube_profiles(lines())
    STATE["ref"] = reference()
    break_lines(5, "root")
    check("old: deleting history cuts the old lines", lost_count() == STATE["n_lines"], "%d" % lost_count())


def s_old_fix():
    m = M()
    w = open_tool()
    log("  old warnings: %s" % w)
    check("old: opening the tool fixes the old lines", lost_count() == 0, "%d lost" % lost_count())
    check("old: no repair errors", not m._REPAIR_ERRORS, str(m._REPAIR_ERRORS[:3]))


def s_old_follow():
    tubes_round("old fixed")
    follow_ok(STATE["ref"], "old")
    structure_ok("old", STATE["ref"])


if PART == "main":
    STEPS = [s_setup, settle, settle, s_make_base, s_A_break, settle, s_A_open, s_A_undo, s_A_follow,
             s_A_thick, s_A_curv_check, s_B, s_B_follow, s_C, s_D, s_E, settle, s_E2]
elif PART == "save_old":
    STEPS = [s_old_save]
else:
    STEPS = [s_setup, settle, settle, s_old_migrate, settle, s_old_migrate2, s_old_open, settle, s_old_fix,
             s_old_follow]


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
    import faulthandler
    STATE["fault"] = open(os.path.join(OUT, "fault.txt"), "w")
    faulthandler.dump_traceback_later(150, repeat=True, file=STATE["fault"])
    cmds.scriptEditorInfo(historyFilename=os.path.join(OUT, "script_editor.txt"), writeHistory=True)
    wrapInstance(int(omui.MQtUtil.mainWindow()), QtWidgets.QWidget).setWindowState(
        QtCore.Qt.WindowMaximized | QtCore.Qt.WindowMinimized)
    QtCore.QTimer.singleShot(9 * 60 * 1000, finish)
    QtCore.QTimer.singleShot(20000, run)


maya.utils.executeDeferred(start)
