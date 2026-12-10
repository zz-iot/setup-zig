#!/usr/bin/env bash
# Download, verify and unpack one Zig toolchain.
#
# Usage: install.sh FILENAME CANONICAL_URL INSTALL_DIR [MIRROR]
#
# Tries community mirrors in random order (or only MIRROR when given), then
# CANONICAL_URL on ziglang.org, and keeps the first download whose minisign
# signature verifies against the Zig Software Foundation key and names
# FILENAME. Unpacks it so INSTALL_DIR contains the `zig` executable.
set -euo pipefail

filename=$1
canonical_url=$2
install_dir=$3
mirror=${4:-}

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=scripts/python.sh
. "$here/python.sh"

zsf_key=RWSGOq2NVecA2UPNdBUZykf1CCb147pkmdtYxgb3Ti+JO/wCYvhbAb/U
source_tag=zz-iot-setup-zig
max_mirrors=4

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

fetch() { # url dest
  curl --fail --location --silent --show-error \
    --connect-timeout 15 --max-time 600 --retry 2 --retry-delay 2 \
    -A "$source_tag" -o "$2" "$1"
}

candidates=()
if [ -n "$mirror" ]; then
  candidates+=("${mirror%/}/$filename?source=$source_tag")
else
  mirrors=$(curl --fail --silent --location --connect-timeout 15 --max-time 30 \
    https://ziglang.org/download/community-mirrors.txt 2>/dev/null || true)
  if [ -n "$mirrors" ]; then
    shuffled=$(printf '%s\n' "$mirrors" | run_python -c '
import random, sys
lines = [l.strip() for l in sys.stdin if l.strip().startswith("https://")]
random.shuffle(lines)
print("\n".join(lines))')
    count=0
    while IFS= read -r m; do
      # Windows Python prints CRLF; a kept CR breaks every mirror URL.
      m=${m%$'\r'}
      [ -n "$m" ] || continue
      [ "$count" -lt "$max_mirrors" ] || break
      candidates+=("${m%/}/$filename?source=$source_tag")
      count=$((count + 1))
    done <<EOF
$shuffled
EOF
  fi
fi
candidates+=("$canonical_url")

archive="$work/$filename"
verified=false
for url in "${candidates[@]}"; do
  base=${url%%\?*}
  query=${url#"$base"}
  echo "Downloading $base"
  rm -f "$archive" "$archive.minisig"
  if ! fetch "$url" "$archive" || ! fetch "$base.minisig$query" "$archive.minisig"; then
    echo "  unavailable, trying the next source"
    continue
  fi
  if run_python "$here/minisign_verify.py" "$zsf_key" "$archive" "$archive.minisig" "$filename"; then
    verified=true
    echo "  signature verified"
    break
  fi
  echo "  signature check failed, trying the next source"
done
if [ "$verified" != true ]; then
  echo "::error::Could not download a verified $filename from any source."
  exit 1
fi

unpack="$work/unpack"
mkdir -p "$unpack"
case "$filename" in
  *.zip)
    if command -v unzip >/dev/null 2>&1; then
      unzip -q "$archive" -d "$unpack"
    elif command -v 7z >/dev/null 2>&1; then
      7z x -y -o"$unpack" "$archive" >/dev/null
    else
      powershell -NoProfile -Command "Expand-Archive -LiteralPath '$archive' -DestinationPath '$unpack'"
    fi
    ;;
  *.tar.xz) tar -xJf "$archive" -C "$unpack" ;;
  *) echo "::error::Unknown archive type: $filename"; exit 1 ;;
esac

top=$(find "$unpack" -mindepth 1 -maxdepth 1 -type d | head -n 1)
if [ -z "$top" ] || { [ ! -f "$top/zig" ] && [ ! -f "$top/zig.exe" ]; }; then
  echo "::error::$filename did not contain a zig executable."
  exit 1
fi
rm -rf "$install_dir"
mkdir -p "$(dirname "$install_dir")"
mv "$top" "$install_dir"
echo "Installed to $install_dir"
