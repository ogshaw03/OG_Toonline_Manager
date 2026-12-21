# -*- coding: utf-8 -*-
"""「toonOutlines_grp を非表示にすると固まる」の診断（利用者の Maya のスクリプトエディタ（Python）で実行する）。
  exec(open(r"<このファイル>", encoding="utf-8").read())
toonOutlines_grp を非表示にして描画し直し、その間 5 秒ごとに Python の処理の場所を書き出す。
結果: %TEMP%\\og_hide_diag.txt（C:\\Users\\<ユーザー>\\AppData\\Local\\Temp\\og_hide_diag.txt）。
シーンには非表示にする以外の変更はしない。"""
import faulthandler
import os
import sys
import tempfile
import time

import maya.cmds as cmds

_p = os.path.join(tempfile.gettempdir(), "og_hide_diag.txt")
_f = open(_p, "w", encoding="utf-8")


def _w(s):
    _f.write(s + "\n")
    _f.flush()


_w("time %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
_w("maya %s  scene %s" % (cmds.about(version=True), cmds.file(q=True, sceneName=True)))
_w("eval mode %s" % cmds.evaluationManager(q=True, mode=True))
for _ov in ("gpuOverride", "evaluationMode", "cachedPlaybackEnable"):
    try:
        _w("optionVar %s = %s" % (_ov, cmds.optionVar(q=_ov)))
    except Exception:
        pass
try:
    _w("evaluators: %s" % cmds.evaluator(q=True, enable=True, name=True))
except Exception:
    pass
try:
    import OG_Toonline_Manager as _og
    _w("OG %s (%s)" % (_og.__version__, _og.__file__))
    _w("override needed %s / active %s / hidden groups %d" % (
        _og._og_override_needed(), _og._edge_override is not None, len(_og._HIDDEN_GROUPS)))
except Exception as _e:
    _w("OG not loaded: %s" % _e)
_jobs = cmds.scriptJob(listJobs=True) or []
_w("scriptJobs: %d" % len(_jobs))
for _j in _jobs:
    _w("  " + _j.strip()[:300])
_w("modules loaded: %s" % sorted(k for k in sys.modules if k.split(".")[0].lower() in (
    "autorig", "autoanim", "mgear", "og_toonline_manager", "og_pipeline", "og_playblast")))
_w("--- hide start")
faulthandler.dump_traceback_later(5, repeat=True, file=_f)
_t0 = time.time()
try:
    cmds.hide("toonOutlines_grp")
    _w("hide returned %.1f s" % (time.time() - _t0))
    cmds.refresh(force=True)
    _w("hide + refresh %.1f s" % (time.time() - _t0))
finally:
    faulthandler.cancel_dump_traceback_later()
    _w("--- done %.1f s" % (time.time() - _t0))
    _f.close()
print("og_hide_diag: %s" % _p)
