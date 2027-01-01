#!/bin/sh
set -eu
cd "$(dirname "$(readlink -f "$0")")"
mkdir -p .tools/uv .tools/cache
export UV_INSTALL_DIR="$PWD/.tools/uv"
export UV_NO_MODIFY_PATH=1
export UV_PYTHON_INSTALL_DIR="$PWD/.tools/python"
export UV_CACHE_DIR="$PWD/.tools/cache/uv"
export UV_PYTHON_PREFERENCE=only-managed
export PYTHONUTF8=1
# An unfinished download cannot start, and older versions lack an option that setup needs.
usable_uv() {
    "$1" pip install --help 2>/dev/null | grep -q -e --excludes
}
if [ -x "$UV_INSTALL_DIR/uv" ] && usable_uv "$UV_INSTALL_DIR/uv"; then
    viewer_uv="$UV_INSTALL_DIR/uv"
elif command -v uv >/dev/null 2>&1 && usable_uv uv; then
    viewer_uv=$(command -v uv)
else
    rm -f "$UV_INSTALL_DIR/uv" "$UV_INSTALL_DIR/uvx"
    viewer_uv_installer="$PWD/.tools/uv-install.sh"
    if command -v curl >/dev/null 2>&1; then
        curl --fail --location --retry 3 https://astral.sh/uv/install.sh -o "$viewer_uv_installer"
    elif command -v wget >/dev/null 2>&1; then
        wget -O "$viewer_uv_installer" https://astral.sh/uv/install.sh
    else
        echo 'Setup needs curl or wget to download its Python manager.' >&2
        exit 1
    fi
    sh "$viewer_uv_installer"
    viewer_uv="$UV_INSTALL_DIR/uv"
fi
export BA_SETUP_UV="$viewer_uv"
# "uv run" would start setup from .venv, which setup may have to rebuild.
"$viewer_uv" python install --no-bin 3.11
viewer_python=$("$viewer_uv" python find --no-project --system 3.11)
exec "$viewer_python" "$PWD/setup/install.py" "$@"
