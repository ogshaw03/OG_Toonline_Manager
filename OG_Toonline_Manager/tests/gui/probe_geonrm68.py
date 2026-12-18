# -*- coding: utf-8 -*-
"""mayapy: _insert_geo_normals（形どおりの法線）が、元のメッシュの法線を変えず、線の法線だけをロック解除・なめらかに
するか。元の法線の編集がヒストリーにある／焼き込み済み・クラスターあり／なし・ハードエッジあり。Undo / Redo も。
v0.1.67 までは、元の編集がヒストリーにあると元のロックを解除していた（164 → 0）。
使い方: mayapy probe_geonrm68.py <リポジトリ>"""
import sys
import maya.standalone
maya.standalone.initialize(name="python")
import maya.cmds as cmds
import maya.api.OpenMaya as om2

REPO = sys.argv[1]
sys.path.insert(0, REPO)
import OG_Toonline_Manager as m


def locked(shape):
    return sum(1 for x in (cmds.polyNormalPerVertex(shape + ".vtx[*]", q=True, freezeNormal=True) or []) if x)


def split_vertices(shape):
    sl = om2.MSelectionList()
    sl.add(shape)
    it = om2.MItMeshFaceVertex(sl.getDagPath(0))
    per = {}
    while not it.isDone():
        per.setdefault(it.vertexId(), []).append(om2.MVector(it.getNormal(om2.MSpace.kObject)))
        it.next()
    return sum(1 for ns in per.values() if any((n - ns[0]).length() > 1e-4 for n in ns))


def fv_normals(shape):
    sl = om2.MSelectionList()
    sl.add(shape)
    it = om2.MItMeshFaceVertex(sl.getDagPath(0))
    out = {}
    while not it.isDone():
        out[(it.faceId(), it.vertexId())] = om2.MVector(it.getNormal(om2.MSpace.kObject))
        it.next()
    return out


def geometric_gap(shape, src_tr):
    """線の面ごとの法線と、元の複製に Maya でロック解除＋全辺なめらかを掛けた物の法線の差の最大。"""
    cmds.undoInfo(stateWithoutFlush=False)      # 比べる相手づくりは Undo に積まない
    ref = cmds.duplicate(src_tr, name="OG_ref", rr=True)[0]
    cmds.delete(ref, ch=True)
    rs = cmds.listRelatives(ref, shapes=True, type="mesh", ni=True, f=True)[0]
    cmds.polyNormalPerVertex(rs + ".vtx[*]", unFreezeNormal=True)
    cmds.polySoftEdge(rs + ".e[*]", angle=180)
    a, b = fv_normals(shape), fv_normals(rs)
    cmds.delete(ref)
    cmds.undoInfo(stateWithoutFlush=True)
    return max((a[k] - b[k]).length() for k in a)


ok_all = True
for hist in (True, False):
    for clus in (True, False):
        cmds.file(new=True, force=True)
        ball = cmds.polySphere(name="ballL", r=1, sx=24, sy=16)[0]
        if not hist:
            cmds.delete(ball, ch=True)
        cmds.polyNormalPerVertex(ball + ".vtx[0:40]", xyz=(0, 0, 1))
        cmds.polySoftEdge(ball + ".e[0:30]", angle=0)
        if not hist:
            cmds.delete(ball, ch=True)
        if clus:
            cmds.cluster(ball)
        src = cmds.listRelatives(ball, shapes=True, type="mesh", ni=True, f=True)[0]
        nb = locked(src)
        dup = cmds.duplicate(ball, name="ballL_screen", rr=True)[0]
        dshape = cmds.listRelatives(dup, shapes=True, type="mesh", ni=True, f=True)[0]
        cmds.delete(dup, constructionHistory=True)
        defm = cmds.textureDeformer(dshape, strength=0, offset=0.0, direction="Normal")[0]
        cmds.connectAttr(src + ".outMesh", defm + ".input[0].inputGeometry", f=True)
        cmds.undoInfo(openChunk=True)
        ok = m._insert_geo_normals(dup, defm)
        cmds.undoInfo(closeChunk=True)
        na = locked(src)
        ll, sv, gg = locked(dshape), split_vertices(dshape), geometric_gap(dshape, ball)
        good = ok and na == nb and ll == 0 and sv == 0 and gg < 1e-3
        cmds.undo()
        u_ok = locked(src) == nb and not m._geo_nrm_nodes(dup)
        cmds.redo()
        r_ok = len(m._geo_nrm_nodes(dup)) == 2 and locked(dshape) == 0 and locked(src) == nb
        ok_all = ok_all and good and u_ok and r_ok
        print("hist=%s cluster=%s: insert %s | source locked %d -> %d | line locked %d split %d geo-gap %.5f | undo %s redo %s => %s" % (
            hist, clus, ok, nb, na, ll, sv, gg, u_ok, r_ok, "OK" if (good and u_ok and r_ok) else "NG"))
print("RESULT", "PASS" if ok_all else "FAIL")
