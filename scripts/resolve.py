#!/usr/bin/env python3
"""Resolve the requested Zig version to a concrete download.

Usage: resolve.py VERSION ZON_PATH RUNNER_OS RUNNER_ARCH

VERSION is an exact release ("0.13.0"), a dev build ("0.16.0-dev.123+abcdef"),
"latest" (newest tagged release), "master" (newest dev build), or empty, which
reads `minimum_zig_version` from ZON_PATH and falls back to "latest".

Prints `key=value` lines: version, target, filename, url (ziglang.org), dev, and
fetch_args (the `zig build` flag that fetches dependencies, empty when this
version has none).
"""

import json
import re
import sys
import urllib.request

INDEX_URL = "https://ziglang.org/download/index.json"

OS_NAMES = {"Linux": "linux", "macOS": "macos", "Windows": "windows"}
ARCH_NAMES = {"X64": "x86_64", "ARM64": "aarch64"}

VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-dev\.(\d+)\+[0-9a-f]+)?$")


class ResolveError(Exception):
    pass


def parse(version):
    m = VERSION_RE.match(version)
    if not m:
        raise ResolveError("not a Zig version: %r" % version)
    major, minor, patch, dev = m.groups()
    return (int(major), int(minor), int(patch)), (int(dev) if dev is not None else None)


def fetch_index():
    req = urllib.request.Request(INDEX_URL, headers={"User-Agent": "zz-iot-setup-zig"})
    last = None
    for _ in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception as e:  # network errors, bad JSON
            last = e
    raise ResolveError("could not read %s: %s" % (INDEX_URL, last))


def latest_release(index):
    releases = []
    for key in index:
        try:
            base, dev = parse(key)
        except ResolveError:
            continue
        if dev is None:
            releases.append((base, key))
    if not releases:
        raise ResolveError("no releases in the Zig download index")
    return max(releases)[1]


def zon_minimum_version(zon_path):
    try:
        with open(zon_path, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return None
    m = re.search(r'\.minimum_zig_version\s*=\s*"([^"]+)"', text)
    return m.group(1) if m else None


def resolve(requested, zon_path, runner_os, runner_arch, index_loader=fetch_index):
    requested = requested.strip()
    if requested == "":
        requested = zon_minimum_version(zon_path) or "latest"
    if requested == "latest":
        requested = latest_release(index_loader())
    elif requested == "master":
        requested = index_loader()["master"]["version"]

    base, dev = parse(requested)
    os_name = OS_NAMES.get(runner_os)
    arch = ARCH_NAMES.get(runner_arch)
    if os_name is None or arch is None:
        raise ResolveError("unsupported runner: %s %s" % (runner_os, runner_arch))

    # Releases before 0.14.1 name the OS first; later ones the architecture.
    # Only recent dev builds remain downloadable, so they all use the later form.
    if dev is None and base < (0, 14, 1):
        target = "%s-%s" % (os_name, arch)
    else:
        target = "%s-%s" % (arch, os_name)
    ext = "zip" if os_name == "windows" else "tar.xz"
    filename = "zig-%s-%s.%s" % (target, requested, ext)
    if dev is None:
        url = "https://ziglang.org/download/%s/%s" % (requested, filename)
    else:
        url = "https://ziglang.org/builds/%s" % filename
    # `zig build --fetch` exists from 0.12.0; 0.15.0 through 0.17.x take
    # `=all` to include lazy dependencies, which later versions always fetch.
    if base < (0, 12, 0):
        fetch_args = ""
    elif dev is None and (0, 15, 0) <= base < (0, 18, 0):
        fetch_args = "--fetch=all"
    else:
        fetch_args = "--fetch"
    return {
        "version": requested,
        "target": "%s-%s" % (arch, os_name),
        "filename": filename,
        "url": url,
        "dev": "true" if dev is not None else "false",
        "fetch_args": fetch_args,
    }


def main(argv):
    if len(argv) != 5:
        sys.stderr.write(__doc__)
        return 2
    try:
        out = resolve(argv[1], argv[2], argv[3], argv[4])
    except ResolveError as e:
        sys.stderr.write("setup-zig: %s\n" % e)
        return 1
    for key, value in out.items():
        print("%s=%s" % (key, value))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
