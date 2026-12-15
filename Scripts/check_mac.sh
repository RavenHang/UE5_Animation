#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
ue="${UE_EDITOR:-$HOME/Desktop/Epic/UE_5.9/Engine/Binaries/Mac/UnrealEditor-Cmd}"
test -x "$ue" || { echo "Set UE_EDITOR to UnrealEditor-Cmd (5.9)" >&2; exit 1; }
unset ANIMGEN_TRAIN_PILOT ANIMGEN_PILOT_REPLICA ROUTE_JSON STAGE_TAG
mkdir -p Saved
log="$(mktemp "$PWD/Saved/check-animgen.XXXXXX")"
"$ue" "$PWD/UE5_Animation.uproject" -run=pythonscript -script="$PWD/Scripts/check_project.py" \
 -NoP4 -unattended -nosound -NullRHI -stdout -FullStdOutLogOutput \
 -DisablePlugins=AllToolsets,AnimationAssistantToolset,SlateInspectorToolset,ConversationToolset,MetaSoundToolset,MVVMToolset,EditorToolset \
 '-ini:Engine:[/Script/PythonScriptPlugin.PythonScriptPluginSettings]:bRunPipInstallOnStartup=False' > "$log" 2>&1 || { tail -90 "$log"; exit 1; }
grep -aE 'LogPython: (ANIMGEN_SETUP_OK|PILOT_VALID|PILOT_REOPENED|DETOUR_VERIFIED|ANIMGEN_PROJECT_OK)' "$log"
grep -q 'LogPython: ANIMGEN_PROJECT_OK' "$log"
