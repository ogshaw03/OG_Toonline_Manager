# -*- coding: utf-8 -*-
"""mayapy: 利用者のシーンで、エッジ線の面の向きの符号（_build_tube_sign）が、ポリゴンのチューブ（nurbsTessellate の出口）の
実際の向き（頂点の多数決）と合うか。5 か所それぞれの内積・距離も出す。チューブが細っていないか（中心線からの最小距離と
断面の円の半径）も見る。使い方: mayapy probe_user_sign.py <リポジトリ> <シーン>"""
import sys
import maya.standalone
maya.standalone.initialize(name="python")
import maya.cmds as cmds
import maya.api.OpenMaya as om2

REPO, SCENE = sys.argv[1], sys.argv[2]
sys.path.insert(0, REPO)
import OG_Toonline_Manager as m

cmds.file(SCENE, open=True, force=True, prompt=False, executeScriptNodes=False, ignoreVersion=True)
lines = sorted(t for t in cmds.ls(type="transform", long=True) or [] if cmds.attributeQuery(m.TAG, node=t, exists=True))
print("fixed", m.fix_tube_profiles(lines))


def vote(tess, crv):
    sl = om2.MSelectionList(); sl.add(tess); sl.add(crv)
    fm = om2.MFnMesh(om2.MFnDependencyNode(sl.getDependNode(0)).findPlug("outputPolygon", False).asMObject())
    fc = om2.MFnNurbsCurve(sl.getDagPath(1))
    pts = fm.getPoints(om2.MSpace.kObject)
    pos = 0
    for i in range(len(pts)):
        cp, _ = fc.closestPoint(pts[i], tolerance=1e-7, space=om2.MSpace.kWorld)
        n = fm.getVertexNormal(i, False, om2.MSpace.kObject)
        pos += 1 if ((pts[i] - cp) * n) > 0 else 0
    return pos / float(len(pts))


bad = []
for ln in lines:
    if not cmds.attributeQuery(m.EDGE_TAG, node=ln, exists=True):
        continue
    sn = m._tube_sign_nodes(ln)
    cn = sn[0] if sn else None
    crv = m._axis_curve_shape(ln)
    tess = m._tube_tess(ln)
    if not (cn and crv and tess):
        bad.append((ln.split("|")[-1], "missing"))
        continue
    v = vote(tess, crv)
    sgn = cmds.getAttr(cn + ".outColorR")
    dots = [round(cmds.getAttr(n + ".outputX"), 4) for n in sn if cmds.nodeType(n) == "vectorProduct"]
    lens = [round(sum(c * c for c in cmds.getAttr(n + ".output3D")[0]) ** 0.5, 5) for n in sn
            if cmds.nodeType(n) == "plusMinusAverage" and cmds.getAttr(n + ".operation") == 2]
    ok = (v >= 0.5) == (sgn > 0)
    if not ok or 0.2 < v < 0.8:
        bad.append((ln.split("|")[-1], "vote %.2f sign %s dots %s |P-C| %s" % (v, sgn, dots, lens)))
print("tubes with wrong/unclear sign:", len(bad))
for b in bad:
    print("  ", b)
