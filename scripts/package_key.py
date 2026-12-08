#!/usr/bin/env python3
"""Print a cache key for the packages a project's build.zig.zon files pin.

Usage: package_key.py ROOT

Collects every dependency `.hash` in ROOT's build.zig.zon files (skipping
fetched packages and build output) and prints a SHA-256 over them, or "none"
when nothing is pinned. Package hashes name their content, so the key changes
only when a dependency does, not on version bumps or other edits.
"""

import hashlib
import os
import re
import sys

SKIP_DIRS = {".git", ".zig-cache", "zig-cache", "zig-out", "zig-pkg", "node_modules"}
HASH_RE = re.compile(r'\.hash\s*=\s*"([^"]+)"')


def package_hashes(root):
    hashes = set()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        if "build.zig.zon" in filenames:
            path = os.path.join(dirpath, "build.zig.zon")
            try:
                with open(path, "r", encoding="utf-8") as f:
                    hashes.update(HASH_RE.findall(f.read()))
            except (OSError, UnicodeDecodeError):
                continue
    return sorted(hashes)


def main(argv):
    if len(argv) != 2:
        sys.stderr.write(__doc__)
        return 2
    hashes = package_hashes(argv[1])
    if not hashes:
        print("none")
    else:
        print(hashlib.sha256("\n".join(hashes).encode()).hexdigest())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
