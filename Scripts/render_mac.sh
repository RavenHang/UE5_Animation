#!/bin/bash
# Render to a new directory in Saved, then encode the verified sequence.
set -euo pipefail
cd "$(dirname "$0")/.."
ue="${UE_EDITOR:-$HOME/Desktop/Epic/UE_5.9/Engine/Binaries/Mac/UnrealEditor-Cmd}"
test -x "$ue" || { echo "Set UE_EDITOR to UnrealEditor-Cmd (5.9)" >&2; exit 1; }
command -v ffmpeg >/dev/null
command -v ffprobe >/dev/null
frames="$PWD/Saved/DetourFrames"
if [[ -n "$(find "$frames" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null || true)" ]]; then
  echo "Move previous frames from $frames before rendering again." >&2
  exit 1
fi
mkdir -p "$frames"
"$ue" "$PWD/UE5_Animation.uproject" /Game/AnimGenLab/Stage -game \
 -LevelSequence=/Game/AnimGenLab/LS_Detour.LS_Detour \
 -MoviePipelineConfig=/Game/AnimGenLab/DetourRender.DetourRender \
 -unattended -NoSplash -NoP4 -nosound -RenderOffscreen -ResX=1600 -ResY=900 -Windowed -ForceRes \
 -stdout -FullStdOutLogOutput -DisablePlugins=AllToolsets,AnimationAssistantToolset,SlateInspectorToolset,ConversationToolset,MetaSoundToolset,MVVMToolset,EditorToolset \
 '-ini:Engine:[/Script/PythonScriptPlugin.PythonScriptPluginSettings]:bRunPipInstallOnStartup=False'
for i in {0..241}; do test -s "$frames/$(printf 'detour.%04d.png' "$i")"; done
ffmpeg -v error -n -framerate 30 -i "$frames/detour.%04d.png" -frames:v 242 -c:v libx264 -crf 16 -preset medium -pix_fmt yuv420p -movflags +faststart "$frames/AnimGen-Demo.mp4"
ffprobe -v error -select_streams v -count_frames -show_entries stream=width,height,codec_name,pix_fmt,r_frame_rate,nb_read_frames "$frames/AnimGen-Demo.mp4"
