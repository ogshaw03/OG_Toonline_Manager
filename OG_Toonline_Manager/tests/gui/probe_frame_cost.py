# -*- coding: utf-8 -*-
"""mayapy: 利用者のシーンの元のメッシュ全部にクラスターを付けて動かし（毎フレーム形が変わる）、
1 フレームあたりの計算の時間を、元のメッシュだけ／殻の線（スクリーン輪郭・背面法・フレネル）／エッジ線 で分けて測る。
エッジ線は、中心線をスムースメッシュプレビューに沿わせる設定（conformToSmoothMeshPreview）ON/OFF でも測る。
各フレームで、測る物の形を om2 で取り出す（取り出した物だけが計算される）。"""
import sys
import time
import maya.standalone
maya.standalone.initialize(name="python")
import maya.cmds as cmds
import maya.api.OpenMaya as om2

REPO, SCENE = sys.argv[1], sys.argv[2]
sys.path.insert(0, REPO)
import OG_Toonline_Manager as m

cmds.file(SCENE, open=True, force=True, prompt=False, executeScriptNodes=False, ignoreVersion=True)
lines = sorted(t for t in cmds.ls(type="transform", long=True) or [] if cmds.attributeQuery(m.TAG, node=t, exists=True))
if hasattr(m, "fix_tube_profiles"):
    m.fix_tube_profiles(lines)
tubes = [l for l in lines if cmds.attributeQuery(m.EDGE_TAG, node=l, exists=True)]
shells = [l for l in lines if l not in tubes]
srcs = sorted(set(s for s in (m._line_source_mesh(l) for l in lines) if s))
print("version", m.__version__, "shells", len(shells), "tubes", len(tubes), "sources", len(srcs))
nv = sum(cmds.polyEvaluate(s, v=True) for s in srcs)
print("source verts total", nv, "smooth preview on", sum(1 for s in srcs if cmds.getAttr(
    cmds.listRelatives(s, shapes=True, type="mesh", ni=True, f=True)[0] + ".displaySmoothMesh")))
for s in srcs:
    c, h = cmds.cluster(s)
    cmds.setKeyframe(h, at="translateY", t=1, v=0)
    cmds.setKeyframe(h, at="translateY", t=61, v=1)


def dags(nodes):
    sl = om2.MSelectionList()
    for n in nodes:
        sl.add(cmds.listRelatives(n, shapes=True, type="mesh", ni=True, f=True)[0])
    return [sl.getDagPath(i) for i in range(sl.length())]


def run(ds, label):
    best = None
    for rep in range(2):
        cmds.currentTime(0)
        t0 = time.time()
        for f in range(1, 31):
            cmds.currentTime(f)
            for d in ds:
                om2.MFnMesh(d).getPoints(om2.MSpace.kWorld)
        dt = (time.time() - t0) / 30 * 1000
        best = dt if best is None else min(best, dt)
    print("%-38s %7.1f ms/frame" % (label, best))
    return best


src_d, shell_d, tube_d = dags(srcs), dags(shells), dags(tubes)
a = run(src_d, "sources only")
b = run(src_d + shell_d, "sources + shells")
c = run(src_d + tube_d, "sources + tubes")
print("=> shells add %.1f ms, tubes add %.1f ms" % (b - a, c - a))
for pe in cmds.ls(type="polyEdgeToCurve") or []:
    cmds.setAttr(pe + ".conformToSmoothMeshPreview", 0)
d = run(src_d + tube_d, "sources + tubes (conform OFF)")
print("=> tubes add %.1f ms with conform OFF" % (d - a))

# 殻の線の内訳: 形どおりの法線（polyNormalPerVertex + polySoftEdge）と曲率用カラーセット（createColorSet + polyColorPerVertex）を
# 素通し（nodeState=1）にしたときの差
geo = [n for t in ("polySoftEdge", "polyNormalPerVertex") for n in (cmds.ls(type=t) or []) if m._attr_exists(n, m.GEO_NRM_MARK)]
col = [n for t in ("createColorSet", "polyColorPerVertex") for n in (cmds.ls(type=t) or [])
       if any(m._attr_exists(l, m.SCRN_TAG) for l in (cmds.listHistory(n, future=True, pruneDagObjects=True) or []) if False) or True]
col = [n for n in col if cmds.listHistory(n, future=True) and any(
    cmds.attributeQuery(m.TAG, node=(cmds.listRelatives(s, parent=True, f=True) or [s])[0], exists=True)
    for s in cmds.ls(cmds.listHistory(n, future=True) or [], type="mesh"))]
print("geo normal nodes", len(geo), "color nodes", len(col))
for n in geo:
    cmds.setAttr(n + ".nodeState", 1)
e = run(src_d + shell_d, "shells, geo normals bypassed")
for n in col:
    cmds.setAttr(n + ".nodeState", 1)
f = run(src_d + shell_d, "shells, + color set bypassed")
print("=> geo normals %.1f ms, color set %.1f ms, rest (deformer etc.) %.1f ms" % (b - e, e - f, f - a))
