#!/usr/bin/env bash
# Rebuilds the architecture diagram and compiles the final LaTeX report.
# Requires: python3 with matplotlib, and tectonic.
set -euo pipefail
cd "$(dirname "$0")"
python3 architecture.py
tectonic --keep-logs=false final-report.tex
echo "Wrote $PWD/final-report.pdf"
