#!/bin/bash
# QA visual headless com Xvfb + adb falso. Uso: tools/qa.sh [pasta_de_saida]
set -e
cd "$(dirname "$0")/.."
OUT=${1:-/workspace/apkit-shots}
export DISPLAY=${DISPLAY:-:99}
export APKIT_HOME=$(mktemp -d) APKIT_APPDATA=$(mktemp -d) FAKE_ADB_STATE=$(mktemp -d)
export APKIT_ADB=$PWD/tests/fake/adb APKIT_SCRCPY=$PWD/tests/fake/scrcpy
mkdir -p "$APKIT_HOME/APKs-demo"
for n in AppAlfa AppBeta AppGama; do cp "${APK_DIR:-$PWD/tests/data}/$n.apk" "$APKIT_HOME/APKs-demo/"; done
pgrep -f "Xvfb $DISPLAY" >/dev/null || (Xvfb $DISPLAY -screen 0 1300x860x24 >/dev/null 2>&1 &) ; sleep 1
python tools/qa_drive.py "$OUT"
