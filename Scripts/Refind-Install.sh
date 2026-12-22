#!/bin/bash
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
WRT_DIR=$(cd "${1:?ZWRT directory required}" && pwd)
grep -Fx 'CONFIG_aarch64=y' "$WRT_DIR/.config"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
sh "$ROOT/Scripts/refind/root/usr/libexec/momo-refind-download" "${REFIND_VERSION:-latest}" arm64 "$TMP"
readelf -h "$TMP/sing-box" | grep 'Machine:.*AArch64'
readelf -l "$TMP/sing-box" > "$TMP/elf-program"
if grep -q 'Requesting program interpreter' "$TMP/elf-program"; then
    grep -q 'Requesting program interpreter: /lib/ld-musl-aarch64.so.1' "$TMP/elf-program"
fi
mkdir -p "$WRT_DIR/files"
cp -a "$ROOT/Scripts/refind/root/." "$WRT_DIR/files/"
chmod 755 "$WRT_DIR/files/usr/libexec/momo-refind" "$WRT_DIR/files/usr/libexec/momo-refind-download" "$WRT_DIR/files/usr/libexec/rpcd/momo.refind"
install -Dm755 "$TMP/sing-box" "$WRT_DIR/files/usr/bin/sing-box"
install -Dm600 "$TMP/release-meta.json" "$WRT_DIR/files/etc/momo/refind-core/current.json"
cp "$TMP/release-meta.json" "$ROOT/refind-release.json"
jq -er '.version' "$TMP/release-meta.json" > "$ROOT/sing-box-version.txt"
cat "$ROOT/refind-release.json"
