# -*- coding: utf-8 -*-
"""mayapy: _trim_line_nodes（_prepare_scrn_lines の中）で、殻の線の形・法線（面ごとの法線も）が変わらず、
毎フレームの計算が減るか。元のメッシュ全部をクラスターで動かす。"""
import sys
import time
import faulthandler
faulthandler.enable()
import maya.standalone
maya.standalone.initialize(name="python")
import maya.cmds as cmds
import maya.api.OpenMaya as om2

REPO, SCENE = sys.argv[1], sys.argv[2]
sys.path.insert(0, REPO)
import OG_Toonline_Manager as m

cmds.file(SCENE, open=True, force=True, prompt=False, executeScriptNodes=False, ignoreVersion=True)
lines = sorted(t for t in cmds.ls(type="transform", long=True) or [] if cmds.attributeQuery(m.TAG, node=t, exists=True))
shells = [l for l in lines if cmds.attributeQuery(m.SCRN_TAG, node=l, exists=True)
          or cmds.attributeQuery(m.FRES_TAG, node=l, exists=True)]
srcs = sorted(set(s for s in (m._line_source_mesh(l) for l in shells) if s))
for s in srcs:
    c, h = cmds.cluster(s)
    cmds.setKeyframe(h, at="translateY", t=1, v=0)
    cmds.setKeyframe(h, at="translateY", t=61, v=1)
sl = om2.MSelectionList()
for l in shells:
    sl.add(cmds.listRelatives(l, shapes=True, type="mesh", ni=True, f=True)[0])
dags = [sl.getDagPath(i) for i in range(sl.length())]
sl2 = om2.MSelectionList()
for s in srcs:
    sl2.add(cmds.listRelatives(s, shapes=True, type="mesh", ni=True, f=True)[0])
sdags = [sl2.getDagPath(i) for i in range(sl2.length())]


def run(ds):
    best = None
    for rep in range(2):
        cmds.currentTime(0)
        t0 = time.time()
        for f in range(1, 31):
            cmds.currentTime(f)
            for d in ds:
                fn = om2.MFnMesh(d)
                fn.getPoints(om2.MSpace.kWorld)
                fn.getNormals()
        dt = (time.time() - t0) / 30 * 1000
        best = dt if best is None else min(best, dt)
    return best


def snap():
    cmds.currentTime(23)
    out = []
    for d in dags:
        fn = om2.MFnMesh(d)
        it = om2.MItMeshFaceVertex(d)
        fvn = []
        while not it.isDone():
            fvn.append(om2.MVector(it.getNormal(om2.MSpace.kObject)))
            it.next()
        out.append((fn.getPoints(om2.MSpace.kWorld), fvn))
    return out


def diff(a, b):
    import math
    wp = 0.0
    nbad = ntot = nonfinite = 0
    for (pa, na), (pb, nb) in zip(a, b):
        if len(pa) != len(pb) or len(na) != len(nb):
            return "count differs"
        wp = max([wp] + [pa[i].distanceTo(pb[i]) for i in range(len(pa))])
        for i in range(len(na)):
            x, y = na[i], nb[i]
            if not all(math.isfinite(v) for v in (x.x, x.y, x.z, y.x, y.y, y.z)):
                nonfinite += 1
                continue
            ntot += 1
            if (x - y).length() > 1e-4:
                nbad += 1
    return "max point diff %.6f, face-vertex normals differing %d / %d (non-finite skipped %d)" % (wp, nbad, ntot, nonfinite)


base = run(sdags)
before = run(sdags + dags) - base
ref = snap()
m._TRIM_DONE.clear()
t0 = time.time()
m._prepare_scrn_lines()
print("prepare (trim) %.2f s" % (time.time() - t0))
cmds.undo()
st = sum(1 for l in shells for n in m._geo_nrm_nodes(l) if cmds.getAttr(n + ".nodeState") == 1)
print("right after: one undo -> bypassed geo nodes:", st)
cmds.redo()
st = sum(1 for l in shells for n in m._geo_nrm_nodes(l) if cmds.getAttr(n + ".nodeState") == 1)
print("redo -> bypassed geo nodes:", st)
states = {}
for l in shells:
    d = m._line_deformer(l)
    for n in ([d] if d else []) + m._geo_nrm_nodes(l):
        k = (cmds.nodeType(n), cmds.getAttr(n + ".nodeState"))
        states[k] = states.get(k, 0) + 1
print("node states", sorted(states.items()), flush=True)
after = run(sdags + dags) - base
print("shells %d: %.1f -> %.1f ms/frame" % (len(shells), before, after), flush=True)
print("same shape:", diff(ref, snap()))
t0 = time.time()
m._prepare_scrn_lines()
print("second prepare %.3f s" % (time.time() - t0))
