#!/usr/bin/env python3
"""Helpers for the build cache: the Zig cache directory minus fetched packages.

Usage:
  build_cache.py scope WORKFLOW JOB MATRIX_JSON
      Print a key component naming one job of one workflow: the job id plus a
      short hash of the workflow, job and matrix values, so each matrix job
      keeps its own cache.
  build_cache.py trim DIR LIMIT_MIB
      If DIR, not counting its `p` directory (packages, cached separately),
      holds more than LIMIT_MIB MiB, delete everything in it but `p`, so this
      run starts clean and saves a smaller cache. A limit of 0 never trims.
"""

import hashlib
import os
import re
import shutil
import sys

PACKAGES = "p"


def scope(workflow, job, matrix_json):
    digest = hashlib.sha256("\n".join([workflow, job, matrix_json]).encode()).hexdigest()
    name = re.sub(r"[^A-Za-z0-9_.-]", "_", job)[:40] or "job"
    return "%s-%s" % (name, digest[:12])


def build_size(directory):
    total = 0
    for entry in os.listdir(directory):
        if entry == PACKAGES:
            continue
        path = os.path.join(directory, entry)
        if os.path.islink(path) or not os.path.isdir(path):
            total += os.lstat(path).st_size
            continue
        for dirpath, _, filenames in os.walk(path):
            for name in filenames:
                try:
                    total += os.lstat(os.path.join(dirpath, name)).st_size
                except OSError:
                    pass
    return total


def trim(directory, limit_mib):
    """Return the size in bytes found, and whether the directory was cleared."""
    if not os.path.isdir(directory):
        return 0, False
    size = build_size(directory)
    if limit_mib <= 0 or size <= limit_mib * 1024 * 1024:
        return size, False
    for entry in os.listdir(directory):
        if entry == PACKAGES:
            continue
        path = os.path.join(directory, entry)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        else:
            os.remove(path)
    return size, True


def main(argv):
    if len(argv) == 5 and argv[1] == "scope":
        print(scope(argv[2], argv[3], argv[4]))
        return 0
    if len(argv) == 4 and argv[1] == "trim":
        limit = int(argv[3])
        size, cleared = trim(argv[2], limit)
        mib = size / (1024 * 1024)
        if cleared:
            print("Build cache is %.0f MiB, over the %d MiB limit: cleared it "
                  "(packages kept); this run saves a fresh one." % (mib, limit))
        else:
            print("Build cache is %.0f MiB." % mib)
        return 0
    sys.stderr.write(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
