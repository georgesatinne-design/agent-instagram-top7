#!/usr/bin/env bash
set -euo pipefail
if ! command -v ffmpeg || ! command -v ffprobe; then
  sudo apt-get update -qq
  sudo apt-get install -y --no-install-recommends ffmpeg
fi
ffmpeg -version | sed -n '1p'
ffprobe -version | sed -n '1p'
python -m pip install 'piper-tts==1.3.0' 'faster-whisper==1.2.1'
mkdir -p /tmp/illyadera-voice
for file in fr_FR-siwis-medium.onnx fr_FR-siwis-medium.onnx.json; do
  curl --fail --location --max-time 120 "https://huggingface.co/rhasspy/piper-voices/resolve/49a0d23f04e055f1766e5ad15ea2d121a90fa17a/fr/fr_FR/siwis/medium/$file" -o "/tmp/illyadera-voice/$file"
done
