#!/usr/bin/env bash
# Fetch each project's dependencies, retrying transient failures.
#
# Usage: fetch.sh FETCH_ARGS ATTEMPTS DIR...
#
# Runs `zig build FETCH_ARGS` in each DIR, up to ATTEMPTS times with growing
# pauses. With the package cache restored this needs no network; on a cache
# miss it rides out flaky package hosts.
set -euo pipefail

fetch_args=$1
attempts=$2
shift 2

if [ -z "$fetch_args" ]; then
  echo "::notice::This Zig version has no 'zig build --fetch'; dependencies are fetched by the build."
  exit 0
fi

for dir in "$@"; do
  [ -n "$dir" ] || continue
  n=1
  delay=10
  while :; do
    echo "zig build $fetch_args in $dir (attempt $n of $attempts)"
    if (cd "$dir" && zig build "$fetch_args"); then
      break
    fi
    if [ "$n" -ge "$attempts" ]; then
      echo "::error::Fetching dependencies in $dir failed after $attempts attempts."
      exit 1
    fi
    sleep "$delay"
    n=$((n + 1))
    delay=$((delay * 3))
  done
done
