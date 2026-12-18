# Start GUI Maya minimized (in the background), run gui_<name>_check.py, wait for it to quit, show the log.
# Keep this file ASCII only: Windows PowerShell 5.1 misreads UTF-8 without BOM.
# Usage: copy next to gui_<name>_check.py, then
#   & .\run_gui.ps1 -name <name> -repo <tool source folder> -mayaVer 2025 [-outDir <folder>] [-appDir <folder>]
# outDir: where log.txt / script_editor.txt / images go (default: next to this script).
# appDir: MAYA_APP_DIR of the check Maya (default: next to this script). Large: keep it out of
#         folders the user reads (e.g. a verification project): put it in the scratch folder.
param(
    [string]$name = "sample",
    [string]$repo = "D:/path/to/repo",
    [string]$mayaVer = "2025",
    [int]$timeoutSec = 600,
    [string]$outDir = "",
    [string]$appDir = ""
)
$s = $PSScriptRoot
if ($outDir -eq "") { $outDir = $s }
if ($appDir -eq "") { $appDir = "$s\maya_app_dir$mayaVer" }
$out = "$outDir\gui_${name}_$mayaVer"
if (Test-Path $out) { Remove-Item -Recurse -Force $out }
New-Item -ItemType Directory -Force $out | Out-Null
$py = ($s -replace '\\', '/') + "/gui_${name}_check.py"
$mel = "$out\gui_$name.mel"
Set-Content -Encoding ascii $mel ("python(""exec(open(r'" + $py + "', encoding='utf-8').read())"");")
$env:MAYA_APP_DIR = $appDir                          # a settings folder of its own, never the user's
$env:SF_GUI_OUT = $out
$env:SF_GUI_SCRIPTS = $s
$env:SF_REPO = $repo
$env:MAYA_DISABLE_CIP = '1'
$env:MAYA_DISABLE_CER = '1'
$p = Start-Process -FilePath "C:\Program Files\Autodesk\Maya$mayaVer\bin\maya.exe" `
    -ArgumentList '-script', $mel -WindowStyle Minimized -PassThru
$done = $p.WaitForExit($timeoutSec * 1000)
if (-not $done) { Write-Output "TIMEOUT (pid $($p.Id)) - check the watchdog timer in the check script" }
Write-Output "---- log"
if (Test-Path "$out\log.txt") { Get-Content "$out\log.txt" -Encoding utf8 }
Write-Output "---- script editor (errors)"
if (Test-Path "$out\script_editor.txt") {
    Select-String -Path "$out\script_editor.txt" -Pattern "Error|Traceback|Warning" | Select-Object -First 40
}
