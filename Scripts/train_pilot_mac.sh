#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
ue="${UE_EDITOR:-$HOME/Desktop/Epic/UE_5.9/Engine/Binaries/Mac/UnrealEditor-Cmd}"
export ANIMGEN_TRAIN_PILOT=1
mkdir -p "$PWD/Intermediate/AnimGen"
log=$(mktemp "$PWD/Intermediate/AnimGen/pilot_log.XXXXXX")
"$ue" "$PWD/UE5_Animation.uproject" /Engine/Maps/Entry \
 "-ExecutePythonScript=$PWD/Scripts/train_pilot.py" -unattended -NoP4 -NoSplash -nosound -NullRHI \
 -NoRestoreOpenAssetTabs -NoSaveConfig -stdout -FullStdOutLogOutput \
 -DisablePlugins=AllToolsets,AnimationAssistantToolset,SlateInspectorToolset,ConversationToolset,MetaSoundToolset,MVVMToolset,EditorToolset \
 -EnablePlugins=PythonScriptPlugin,EditorScriptingUtilities,SequencerScripting \
 '-ini:Engine:[/Script/PythonScriptPlugin.PythonScriptPluginSettings]:bRunPipInstallOnStartup=False' 2>&1 | tee "$log"
# The Mac editor may exit with status zero after a Python exception.
grep -Eq 'LogPython: PILOT_(SAVED|REOPENED) ' "$log"
