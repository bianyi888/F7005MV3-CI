#!/bin/bash
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
WRT_DIR=$(cd "${1:?ZWRT directory required}" && pwd)
grep -Fx 'CONFIG_aarch64=y' "$WRT_DIR/.config"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
sh "$ROOT/Scripts/singbox/root/usr/libexec/momo-singbox-download" "${SING_BOX_VERSION:-latest}" arm64 "$TMP"
readelf -h "$TMP/sing-box" | grep 'Machine:.*AArch64'
readelf -l "$TMP/sing-box" > "$TMP/elf-program"
if grep -q 'Requesting program interpreter' "$TMP/elf-program"; then
    grep -q 'Requesting program interpreter: /lib/ld-musl-aarch64.so.1' "$TMP/elf-program"
fi
mkdir -p "$WRT_DIR/files"
cp -a "$ROOT/Scripts/singbox/root/." "$WRT_DIR/files/"
chmod 755 "$WRT_DIR/files/usr/libexec/momo-singbox" "$WRT_DIR/files/usr/libexec/momo-singbox-download" "$WRT_DIR/files/usr/libexec/rpcd/momo.singbox"
install -Dm755 "$TMP/sing-box" "$WRT_DIR/files/usr/bin/sing-box"
install -Dm600 "$TMP/release-meta.json" "$WRT_DIR/files/etc/momo/singbox-core/current.json"
cp "$TMP/release-meta.json" "$ROOT/sing-box-release.json"
jq -er '.version' "$TMP/release-meta.json" > "$ROOT/sing-box-version.txt"
cat "$ROOT/sing-box-release.json"
