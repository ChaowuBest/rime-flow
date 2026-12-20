#!/usr/bin/env bash
# Bootstrap the exact Trime source used by android/trime.patch.
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
LOCK_FILE=${TRIME_LOCK_FILE:-"$SCRIPT_DIR/trime-source.lock"}
PATCH_FILE=${TRIME_PATCH_FILE:-"$SCRIPT_DIR/trime.patch"}
SOURCE_DIR=${TRIME_SOURCE_DIR:-"$SCRIPT_DIR/trime-src"}
DRY_RUN=0
VERIFY_ONLY=0
usage() {
  printf 'Usage: %s [--dry-run] [--verify] [--source-dir DIR]\n' "${0##*/}"
}
while (($#)); do
  case $1 in
    --dry-run) DRY_RUN=1 ;;
    --verify) VERIFY_ONLY=1 ;;
    --source-dir) (($# >= 2)) || { usage >&2; exit 2; }; SOURCE_DIR=$2; shift ;;
    -h|--help) usage; exit 0 ;;
    *) printf 'unknown argument: %s\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

for tool in git sha256sum; do command -v "$tool" >/dev/null || { echo "missing required command: $tool" >&2; exit 127; }; done
[[ -r $LOCK_FILE && -r $PATCH_FILE ]] || { echo 'lock or patch file is missing' >&2; exit 1; }
# shellcheck disable=SC1090
source "$LOCK_FILE"
: "${UPSTREAM_REPOSITORY:?missing UPSTREAM_REPOSITORY}" "${UPSTREAM_TAG:?missing UPSTREAM_TAG}"
: "${UPSTREAM_COMMIT:?missing UPSTREAM_COMMIT}" "${PATCH_SHA256:?missing PATCH_SHA256}"
actual_patch=$(sha256sum "$PATCH_FILE" | awk '{print $1}')
[[ $actual_patch == "$PATCH_SHA256" ]] || { echo "patch hash mismatch: $actual_patch" >&2; exit 1; }

if [[ -e $SOURCE_DIR && ! -d $SOURCE_DIR/.git ]]; then
  echo "source path exists but is not a git checkout: $SOURCE_DIR" >&2; exit 1
fi
if [[ ! -e $SOURCE_DIR ]]; then
  if ((VERIFY_ONLY || DRY_RUN)); then
    echo "would clone $UPSTREAM_REPOSITORY at $UPSTREAM_COMMIT into $SOURCE_DIR"
    exit 0
  fi
  git clone "$UPSTREAM_REPOSITORY" "$SOURCE_DIR"
fi
cd "$SOURCE_DIR"
[[ $(git rev-parse --is-inside-work-tree) == true ]] || { echo 'not a git worktree' >&2; exit 1; }
current=$(git rev-parse HEAD)
if ((VERIFY_ONLY)); then
  if [[ $current == "$UPSTREAM_COMMIT" ]]; then
    git submodule status --recursive >/dev/null
    if git apply --reverse --check "$PATCH_FILE" 2>/dev/null; then
      echo "verified Trime $UPSTREAM_TAG ($UPSTREAM_COMMIT), patch $actual_patch"
      exit 0
    fi
  fi
  echo 'checkout is not at the locked upstream commit with the downstream patch applied' >&2
  exit 1
fi
if [[ -n $(git status --porcelain) ]]; then
  if git apply --reverse --check "$PATCH_FILE" 2>/dev/null; then
    echo 'patch already applied; leaving checkout unchanged'
    exit 0
  fi
  echo "refusing dirty checkout: $SOURCE_DIR" >&2
  exit 1
fi
[[ $current == "$UPSTREAM_COMMIT" ]] || {
  if ((DRY_RUN)); then echo "would checkout $UPSTREAM_COMMIT (currently $current)"; exit 0; fi
  git fetch --tags --force origin "$UPSTREAM_TAG"
  git checkout --detach "$UPSTREAM_COMMIT"
}
if ((DRY_RUN)); then
  echo "would initialize submodules and apply patch $PATCH_FILE"
  exit 0
fi
git submodule update --init --recursive
if git apply --check "$PATCH_FILE"; then
  git apply "$PATCH_FILE"
else
  echo 'patch does not apply cleanly; refusing to continue' >&2
  exit 1
fi
printf 'Trime %s (%s), patch %s\n' "$UPSTREAM_TAG" "$UPSTREAM_COMMIT" "$actual_patch"
