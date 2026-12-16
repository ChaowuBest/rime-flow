#!/bin/sh
# Fetch the public Chinese documentation that eval/typo_build.py reads, at fixed commits.
# Usage: sh eval/typo_fetch_docs.sh OUT_DIR   (OUT_DIR must not exist yet)
# Licences: Kubernetes website and React zh-hans docs CC BY 4.0; MDN translated-content
# CC BY-SA 2.5. Only Markdown pages are kept; nothing is modified.
set -eu
out=$1
[ ! -e "$out" ] || { echo "refusing to overwrite $out" >&2; exit 1; }
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
fetch() { # name url commit subdir...
  name=$1 url=$2 commit=$3; shift 3
  git -C "$tmp" init -q "$name"
  git -C "$tmp/$name" remote add origin "$url"
  git -C "$tmp/$name" sparse-checkout set --no-cone "$@"
  git -C "$tmp/$name" fetch -q --depth 1 --filter=blob:none origin "$commit"
  git -C "$tmp/$name" checkout -q FETCH_HEAD
  test "$(git -C "$tmp/$name" rev-parse HEAD)" = "$commit"
}
fetch kubernetes https://github.com/kubernetes/website.git fb6f79ec4d7a599f0f6aee7c707ec3c0f48aa986 /content/zh-cn/docs/
fetch react https://github.com/reactjs/zh-hans.react.dev.git 2c4224f68861ed10118a91bda56a9edb0f28ef5f /src/content/
fetch mdn https://github.com/mdn/translated-content.git 998ec64086cef82c9cd833621128746edf5f2760 \
  /files/zh-cn/web/javascript/guide/ /files/zh-cn/web/http/guides/ /files/zh-cn/web/css/guides/ \
  /files/zh-cn/web/index.md /files/zh-cn/web/css/index.md /files/zh-cn/web/http/index.md /files/zh-cn/web/javascript/index.md
mkdir -p "$out"
cp -R "$tmp/kubernetes/content/zh-cn/docs" "$out/kubernetes"
cp -R "$tmp/react/src/content" "$out/react"
cp -R "$tmp/mdn/files/zh-cn" "$out/mdn"
echo "mdn 998ec64086cef82c9cd833621128746edf5f2760" > "$out/mdn.commit"
for d in kubernetes react mdn; do printf '%s %s pages\n' "$d" "$(find "$out/$d" -name '*.md' | wc -l)"; done
