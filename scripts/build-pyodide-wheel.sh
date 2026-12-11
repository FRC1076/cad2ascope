#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
# Compile fast-simplification for Pyodide (WebAssembly), for the browser page (docs/design-history/web-preview-plan.md).
# PyPI has no WebAssembly wheel for it. pyodide-build downloads Pyodide's cross-build files and Emscripten itself
# the first time (a few minutes; cached after that). Needs uv, git and a C++ compiler toolchain; no admin rights.
#
# Usage: scripts/build-pyodide-wheel.sh <out-dir>
# Prints the wheel's path on its last line.
set -euo pipefail

OUT=$(mkdir -p "${1:?usage: $0 <out-dir>}" && cd "$1" && pwd)
ROOT=$(cd "$(dirname "$0")/.." && pwd)
# Keep these with PYODIDE_VERSION in scripts/build-web.py: the wheel only loads in the Pyodide it was built for.
PYODIDE_BUILD=0.39.4
PYODIDE_VERSION=314.0.8
VERSION=$(uv run --no-project python - "$ROOT/uv.lock" <<'EOF'
import sys, tomllib
lock = tomllib.load(open(sys.argv[1], "rb"))
print(next(p["version"] for p in lock["package"] if p["name"] == "fast-simplification"))
EOF
)

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
# The source release, checked against the hash PyPI publishes for it.
read -r URL SHA < <(curl -fsSL "https://pypi.org/pypi/fast-simplification/$VERSION/json" | uv run --no-project python -c '
import json, sys
(s,) = [u for u in json.load(sys.stdin)["urls"] if u["packagetype"] == "sdist"]
print(s["url"], s["digests"]["sha256"])')
curl -fsSL "$URL" -o "$WORK/src.tar.gz"
echo "$SHA  $WORK/src.tar.gz" | shasum -a 256 -c - >&2
tar xzf "$WORK/src.tar.gz" -C "$WORK"

# Pyodide 314 is Python 3.14, and its cross-build files need the same Python on the host.
PYODIDE=(uvx --python 3.14 --from "pyodide-build==$PYODIDE_BUILD" pyodide)
"${PYODIDE[@]}" xbuildenv install "$PYODIDE_VERSION" >&2
# nanobind's headers call fprintf without including <cstdio>, which only the WebAssembly compiler notices.
(cd "$WORK/fast_simplification-$VERSION" &&
  CXXFLAGS="-include cstdio" "${PYODIDE[@]}" build --outdir "$OUT" . >&2)
ls "$OUT"/fast_simplification-"$VERSION"-*pyemscripten*_wasm32.whl
echo "built for Pyodide $PYODIDE_VERSION" >&2
