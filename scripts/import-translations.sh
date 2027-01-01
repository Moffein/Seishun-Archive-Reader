#!/bin/sh
set -eu
cd "$(dirname "$(readlink -f "$0")")/.."
exec .venv/bin/python -B import/translation_packs.py
