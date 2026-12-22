#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
export MUJOCO_GL="${MUJOCO_GL:-egl}"
export PYTHONDONTWRITEBYTECODE=1
exec python -X utf8 studio.py "$@"
