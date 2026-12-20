#!/usr/bin/env bash
# Project-owned Rime files that an existing installation may update in place.
# Personal terms, user dictionaries, custom patches and custom themes are excluded.
push_public_rime() {
  local adb=$1
  local rime_dir=$2
  local remote=$3
  local rel parent
  local files=()

  for rel in "$rime_dir"/lua/mixed_*.lua; do
    [[ -f $rel ]] && files+=("lua/$(basename "$rel")")
  done
  for rel in mixed-input/english.tsv mixed-input/pinyin.tsv mixed-input/librime_mixed_input.so mixed_birds.dict.yaml; do
    [[ -f "$rime_dir/$rel" ]] && files+=("$rel")
  done

  for rel in "${files[@]}"; do
    parent=$(dirname "$remote/$rel")
    "$adb" shell mkdir -p "$parent" >/dev/null
    "$adb" push "$rime_dir/$rel" "$remote/$rel" >/dev/null
  done
}
