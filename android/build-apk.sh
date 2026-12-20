#!/usr/bin/env bash
# Build the Android arm64 release APK from a clean Trime checkout.
set -euo pipefail

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
BUILD_DIR=${RIME_FLOW_ANDROID_BUILD_DIR:-"$ROOT/.work/android"}
OUT_DIR=${RIME_FLOW_ANDROID_OUT_DIR:-"$ROOT/.work/android-out"}
SDK_ROOT=${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}
NDK_ROOT=${ANDROID_NDK_HOME:-${ANDROID_NDK_ROOT:-}}
NDK_VERSION=${NDK_VERSION:-30.0.16248370}
SDK_PLATFORM=${SDK_PLATFORM:-android-37.0}
BUILD_TOOLS_VERSION=${BUILD_TOOLS_VERSION:-37.0.0}
TARGET=aarch64-linux-android
ABI=arm64-v8a
API_LEVEL=${API_LEVEL:-30}
LUA_VERSION=5.4.9
LUA_SHA256=2335b6c582a52654f94612bf10d2f4672805d05329aa6568b1d8cd9e5c6fb8e6
LUA_URL="https://www.lua.org/ftp/lua-${LUA_VERSION}.tar.gz"

[[ -n $SDK_ROOT && -d $SDK_ROOT ]] || { echo 'ANDROID_HOME/ANDROID_SDK_ROOT is not set or does not exist' >&2; exit 2; }
if [[ -z $NDK_ROOT ]]; then
  NDK_ROOT="$SDK_ROOT/ndk/$NDK_VERSION"
fi
[[ -d $NDK_ROOT ]] || { echo "Android NDK not found: $NDK_ROOT" >&2; exit 2; }
HOST_TAG=linux-x86_64
case $(uname -s) in
  Linux) HOST_TAG=linux-x86_64 ;;
  Darwin) HOST_TAG=darwin-x86_64 ;;
  *) echo "unsupported build host: $(uname -s)" >&2; exit 2 ;;
esac
NDK_BIN="$NDK_ROOT/toolchains/llvm/prebuilt/$HOST_TAG/bin"
CC="$NDK_BIN/aarch64-linux-android${API_LEVEL}-clang"
AR="$NDK_BIN/llvm-ar"
RANLIB="$NDK_BIN/llvm-ranlib"
[[ -x $CC && -x $AR && -x $RANLIB ]] || { echo "Android NDK toolchain missing under $NDK_BIN" >&2; exit 2; }

mkdir -p "$BUILD_DIR" "$OUT_DIR"

# Lua 5.4 static, needed by the root Rime plugin on Android.
LUA_TARBALL="$BUILD_DIR/lua-${LUA_VERSION}.tar.gz"
LUA_SRC="$BUILD_DIR/lua54-src"
LUA_LIB_DIR="$BUILD_DIR/lua54"
if [[ ! -f $LUA_TARBALL ]]; then
  curl -fsSL "$LUA_URL" -o "$LUA_TARBALL.tmp"
  mv "$LUA_TARBALL.tmp" "$LUA_TARBALL"
fi
printf '%s  %s\n' "$LUA_SHA256" "$LUA_TARBALL" | sha256sum --check --status
rm -rf "$LUA_SRC"
mkdir -p "$LUA_SRC"
tar -xzf "$LUA_TARBALL" -C "$LUA_SRC" --strip-components=1
make -C "$LUA_SRC/src" -j"$(getconf _NPROCESSORS_ONLN)" liblua.a \
  CC="$CC" AR="$AR rcu" RANLIB="$RANLIB" MYCFLAGS="-DLUA_USE_POSIX"
mkdir -p "$LUA_LIB_DIR"
cp "$LUA_SRC/src/liblua.a" "$LUA_LIB_DIR/liblua54.a"

# Rust native libraries for Android.
export CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER="$CC"
export MIXED_LUA54_LIB="$LUA_LIB_DIR"
export CC_aarch64_linux_android="$CC"
export CXX_aarch64_linux_android="$NDK_BIN/aarch64-linux-android${API_LEVEL}-clang++"
(cd "$ROOT" && cargo build --locked --release --target "$TARGET" --manifest-path Cargo.toml)
(cd "$ROOT/voice/android" && cargo build --locked --release --target "$TARGET")
SHERPA_LIBS="$ROOT/voice/android/target/sherpa-onnx-prebuilt/jniLibs/$ABI"
[[ -f $SHERPA_LIBS/libsherpa-onnx-c-api.so && -f $SHERPA_LIBS/libonnxruntime.so ]] ||
  { echo "sherpa-onnx Android libraries missing under $SHERPA_LIBS" >&2; exit 2; }

# Recreate the pinned Trime source and apply the downstream patch.
TRIME_SOURCE_DIR="$BUILD_DIR/trime-src" "$ROOT/android/build-trime.sh" --source-dir "$BUILD_DIR/trime-src"
JNI_DIR="$BUILD_DIR/trime-src/app/src/main/jniLibs/$ABI"
mkdir -p "$JNI_DIR"
cp "$ROOT/target/$TARGET/release/librime_mixed_input.so" "$JNI_DIR/"
cp "$ROOT/voice/android/target/$TARGET/release/librime_flow_voice_android.so" "$JNI_DIR/"
cp "$SHERPA_LIBS/libsherpa-onnx-c-api.so" "$SHERPA_LIBS/libonnxruntime.so" "$JNI_DIR/"

# Build the release APK. Keystore properties are read by Gradle when present.
(
  cd "$BUILD_DIR/trime-src"
  BUILD_ABI="$ABI" \
    BUILD_VERSION_NAME="${BUILD_VERSION_NAME:-3.3.13}" \
    ./gradlew --no-daemon --console=plain :app:assembleRelease
)

APK_SOURCE=$(find "$BUILD_DIR/trime-src/app/build/outputs/apk/release" -maxdepth 1 -name "*${ABI}*release.apk" -print -quit 2>/dev/null || true)
[[ -n $APK_SOURCE && -f $APK_SOURCE ]] || { echo 'release APK was not produced' >&2; exit 1; }
APK_DEST="$OUT_DIR/rime-flow-android-arm64.apk"
cp "$APK_SOURCE" "$APK_DEST"
if [[ -x $SDK_ROOT/build-tools/$BUILD_TOOLS_VERSION/apksigner ]]; then
  "$SDK_ROOT/build-tools/$BUILD_TOOLS_VERSION/apksigner" verify --verbose "$APK_DEST"
fi
(cd "$OUT_DIR" && sha256sum "$(basename "$APK_DEST")") | tee "$APK_DEST.sha256"
printf 'APK=%s\n' "$APK_DEST"
