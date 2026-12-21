#!/usr/bin/env bash
# Build the pinned librime and its plugins over the prebuilt copy in the fcitx5-android tree.
# Called by build.sh, with its variables. The recipe follows fcitx5-android/prebuilder.
set -euo pipefail
: "${SRC:?}" "${CACHE:?}" "${HERE:?}" "${BUILD_ABI:?}" "${ANDROID_HOME:?}" "${NDK_VERSION:?}"
# shellcheck source=source.lock
source "$HERE/source.lock"

PREBUILT="$SRC/lib/fcitx5/src/main/cpp/prebuilt"
stamp=$(cat "$HERE/source.lock" "$HERE"/librime/*.patch "${BASH_SOURCE[0]}" | sha256sum | cut -c1-16)
work="$CACHE/librime/$stamp"
out="$work/$BUILD_ABI"

fetch() { # directory repository commit patch
  [[ -f $1/.patched ]] && return
  rm -rf "$1"; git init -q "$1"
  git -C "$1" fetch -q --depth 1 "$2" "$3"
  git -C "$1" checkout -q --detach FETCH_HEAD
  git -C "$1" apply "$HERE/librime/$4.patch"
  touch "$1/.patched"
}

if [[ ! -f $out/lib/librime.a ]]; then
  fetch "$work/src" https://github.com/rime/librime.git "$LIBRIME_COMMIT" librime
  fetch "$work/src/plugins/lua" https://github.com/hchunhui/librime-lua.git "$LIBRIME_LUA_COMMIT" librime-lua
  fetch "$work/src/plugins/octagram" https://github.com/lotem/librime-octagram.git "$LIBRIME_OCTAGRAM_COMMIT" librime-octagram
  fetch "$work/src/plugins/predict" https://github.com/rime/librime-predict.git "$LIBRIME_PREDICT_COMMIT" librime-predict
  roots=
  for name in boost glog yaml-cpp leveldb marisa opencc lua; do roots+="$PREBUILT/$name/$BUILD_ABI;"; done
  tools=$(printf '%s\n' "$ANDROID_HOME"/cmake/3.31.*/bin | tail -1)
  "$tools/cmake" -S "$work/src" -B "$work/build-$BUILD_ABI" -G Ninja \
    -DCMAKE_MAKE_PROGRAM="$tools/ninja" \
    -DCMAKE_TOOLCHAIN_FILE="$ANDROID_HOME/ndk/$NDK_VERSION/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI="$BUILD_ABI" -DANDROID_PLATFORM=23 -DANDROID_STL=c++_shared \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$out.tmp" -DCMAKE_FIND_ROOT_PATH="$roots" \
    -DBUILD_SHARED_LIBS=OFF -DBUILD_STATIC=ON -DBUILD_TEST=OFF -DBUILD_TOOLS=OFF -DALSO_LOG_TO_STDERR=ON
  "$tools/cmake" --build "$work/build-$BUILD_ABI"
  "$tools/cmake" --install "$work/build-$BUILD_ABI"
  "$ANDROID_HOME/ndk/$NDK_VERSION/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip" --strip-unneeded "$out.tmp/lib/librime.a"
  rm -rf "$out"; mv "$out.tmp" "$out"
fi
if ! cmp -s "$out/lib/librime.a" "$PREBUILT/librime/$BUILD_ABI/lib/librime.a"; then
  cp "$out/lib/librime.a" "$PREBUILT/librime/$BUILD_ABI/lib/librime.a"
  cp "$out"/include/*.h "$PREBUILT/librime/$BUILD_ABI/include/"
fi
