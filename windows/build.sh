#!/usr/bin/env bash
# Build the Windows package on Linux: a zip with the plugin, Wanxiang, the sentence model, a small
# Python and two .bat files. Needs Rust with the x86_64-pc-windows-gnu target, uv, curl and 7z.
set -euo pipefail

HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
ROOT=$(cd -- "$HERE/.." && pwd)
CACHE=${RIME_FLOW_WINDOWS_CACHE:-"$ROOT/.work/windows-build"}
OUT=${RIME_FLOW_WINDOWS_OUT_DIR:-"$ROOT/.work/windows-out"}
TARGET=x86_64-pc-windows-gnu
PYTHON=3.13.1
PYTHON_SHA256=7b7923ff0183a8b8fca90f6047184b419b108cb437f75fc1c002f9d2f8bcec16
NAME=rime-flow-windows-x64
mkdir -p "$CACHE" "$OUT"

# zig brings the Windows C runtime and linker, so no mingw or Visual Studio is needed.
(cd "$ROOT" && uv run -q --no-project --with cargo-zigbuild==0.25.1 --with ziglang==0.17.1 \
  cargo-zigbuild build --release --locked --lib --target "$TARGET" --target-dir "$CACHE/target")
python3 -B "$ROOT/tools/bootstrap.py" --work-dir "$CACHE/data" --data-dir "$CACHE/words" --force

python="$CACHE/python-$PYTHON-embed-amd64.zip"
[[ -f $python ]] || { curl -fsSL "https://www.python.org/ftp/python/$PYTHON/python-$PYTHON-embed-amd64.zip" -o "$python.part"; mv "$python.part" "$python"; }
printf '%s  %s\n' "$PYTHON_SHA256" "$python" | sha256sum --check --quiet

# A fresh staging directory per build, so that nothing old gets into the package.
stage=$(mktemp -d "$CACHE/stage.XXXXXX")
trap 'rm -rf "${stage:?}"' EXIT
pkg="$stage/$NAME"; app="$pkg/app"
mkdir -p "$app"/{windows,tools,data,private,site,target/release} "$pkg/python"
7z x -y -bd -o"$pkg/python" "$python" >/dev/null
uv pip install -q --python-platform windows --python-version "${PYTHON%.*}" --target "$app/site" --no-deps pypinyin==0.55.0
# The same layout as the repository, because tools/install.py finds its files that way.
cp "$HERE/setup.py" "$app/windows/"
cp "$ROOT"/tools/{install,build_pack,prepare}.py "$app/tools/"
cp -r "$ROOT/lua" "$app/lua"
cp "$ROOT"/data/{mixed_birds.dict.yaml,segment.params} "$app/data/"
cp "$CACHE"/words/{english.tsv,pinyin.tsv,sentence.model} "$app/private/"
cp "$CACHE/target/$TARGET/release/rime_mixed_input.dll" "$app/target/release/"
cp -r "$CACHE/data/wanxiang-src" "$app/wanxiang"
cp "$ROOT/LICENSE" "$pkg/LICENSE.txt"
sed 's/$/\r/' "$HERE/README.md" > "$pkg/说明.txt"
for pair in 安装:install 卸载:uninstall; do
  printf '%s\r\n' '@echo off' "\"%~dp0python\\python.exe\" -B -X utf8 \"%~dp0app\\windows\\setup.py\" ${pair#*:}" \
    'set code=%errorlevel%' 'if not defined RIME_FLOW_NO_PAUSE pause' 'exit /b %code%' > "$pkg/${pair%:*}.bat"
done
(cd "$stage" && 7z a -tzip -mx9 -mcu=on -bd "$stage/$NAME.zip" "$NAME" >/dev/null)
mv -f "$stage/$NAME.zip" "$OUT/$NAME.zip"
(cd "$OUT" && sha256sum "$NAME.zip" | tee "$NAME.zip.sha256")
