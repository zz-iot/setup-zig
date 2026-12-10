"""Unit tests for the action's helper scripts. Run: python3 -m unittest discover tests"""

import base64
import hashlib
import os
import shlex
import stat
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import build_cache  # noqa: E402
import minisign_verify as mv  # noqa: E402
import package_key  # noqa: E402
import resolve  # noqa: E402


# A throwaway Ed25519 signer (RFC 8032), so tests can make minisign files.
def _sign(secret, msg):
    h = hashlib.sha512(secret).digest()
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    public = _encode(mv._mul(a, mv.BASE))
    r = int.from_bytes(hashlib.sha512(h[32:] + msg).digest(), "little") % mv.Q
    big_r = _encode(mv._mul(r, mv.BASE))
    k = int.from_bytes(hashlib.sha512(big_r + public + msg).digest(), "little") % mv.Q
    s = (r + k * a) % mv.Q
    return public, big_r + s.to_bytes(32, "little")


def _encode(pt):
    zinv = mv._inv(pt[2])
    x = pt[0] * zinv % mv.P
    y = pt[1] * zinv % mv.P
    return int.to_bytes(y | ((x & 1) << 255), 32, "little")


SECRET = bytes(range(32))
KEY_ID = b"\x01\x02\x03\x04\x05\x06\x07\x08"
PUBLIC, _ = _sign(SECRET, b"")
PUBLIC_KEY = base64.b64encode(b"Ed" + KEY_ID + PUBLIC).decode()


def make_signature(data, trusted, algorithm=b"ED", key_id=KEY_ID):
    message = hashlib.blake2b(data, digest_size=64).digest() if algorithm == b"ED" else data
    _, sig = _sign(SECRET, message)
    _, global_sig = _sign(SECRET, sig + trusted.encode())
    return "\n".join([
        "untrusted comment: test",
        base64.b64encode(algorithm + key_id + sig).decode(),
        "trusted comment: " + trusted,
        base64.b64encode(global_sig).decode(),
        "",
    ])


class MinisignTest(unittest.TestCase):
    data = b"zig tarball bytes"
    trusted = "timestamp:1\tfile:zig-x.tar.xz\thashed"

    def test_valid_prehashed_signature(self):
        mv.verify(PUBLIC_KEY, self.data, make_signature(self.data, self.trusted), "zig-x.tar.xz")

    def test_valid_legacy_signature(self):
        sig = make_signature(self.data, self.trusted, algorithm=b"Ed")
        mv.verify(PUBLIC_KEY, self.data, sig, "zig-x.tar.xz")

    def test_tampered_file(self):
        sig = make_signature(self.data, self.trusted)
        with self.assertRaisesRegex(mv.VerifyError, "does not match"):
            mv.verify(PUBLIC_KEY, self.data + b"!", sig, "zig-x.tar.xz")

    def test_edited_trusted_comment(self):
        sig = make_signature(self.data, self.trusted).replace("hashed", "hashed2")
        with self.assertRaisesRegex(mv.VerifyError, "not signed"):
            mv.verify(PUBLIC_KEY, self.data, sig, "zig-x.tar.xz")

    def test_signature_for_another_file(self):
        sig = make_signature(self.data, self.trusted)
        with self.assertRaisesRegex(mv.VerifyError, "another file"):
            mv.verify(PUBLIC_KEY, self.data, sig, "zig-y.tar.xz")

    def test_file_name_must_match_exactly(self):
        sig = make_signature(self.data, "timestamp:1\tfile:zig-x.tar.xz.old\thashed")
        with self.assertRaisesRegex(mv.VerifyError, "another file"):
            mv.verify(PUBLIC_KEY, self.data, sig, "zig-x.tar.xz")

    def test_other_key(self):
        sig = make_signature(self.data, self.trusted, key_id=b"\x00" * 8)
        with self.assertRaisesRegex(mv.VerifyError, "different key"):
            mv.verify(PUBLIC_KEY, self.data, sig, "zig-x.tar.xz")

    def test_malformed_signature_file(self):
        with self.assertRaises(mv.VerifyError):
            mv.verify(PUBLIC_KEY, self.data, "untrusted comment: x\n", "zig-x.tar.xz")

    def test_rfc8032_vector(self):
        # RFC 8032 section 7.1, test 2.
        public = bytes.fromhex("3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c")
        sig = bytes.fromhex(
            "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da"
            "085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00")
        self.assertTrue(mv.ed25519_verify(public, b"\x72", sig))
        self.assertFalse(mv.ed25519_verify(public, b"\x73", sig))


INDEX = {
    "master": {"version": "0.18.0-dev.5+abc123"},
    "0.17.1": {}, "0.9.1": {}, "0.14.0": {}, "0.17.0": {},
}


def res(version, os_name="Linux", arch="X64", zon="missing.zon"):
    return resolve.resolve(version, zon, os_name, arch, index_loader=lambda: INDEX)


class ResolveTest(unittest.TestCase):
    def test_release_after_naming_change(self):
        r = res("0.17.1")
        self.assertEqual(r["filename"], "zig-x86_64-linux-0.17.1.tar.xz")
        self.assertEqual(r["url"], "https://ziglang.org/download/0.17.1/zig-x86_64-linux-0.17.1.tar.xz")
        self.assertEqual(r["target"], "x86_64-linux")

    def test_release_before_naming_change(self):
        self.assertEqual(res("0.14.0")["filename"], "zig-linux-x86_64-0.14.0.tar.xz")
        self.assertEqual(res("0.14.1")["filename"], "zig-x86_64-linux-0.14.1.tar.xz")

    def test_windows_zip_and_macos(self):
        self.assertEqual(res("0.13.0", "Windows", "ARM64")["filename"], "zig-windows-aarch64-0.13.0.zip")
        self.assertEqual(res("0.17.1", "macOS", "ARM64")["filename"], "zig-aarch64-macos-0.17.1.tar.xz")

    def test_latest_and_master(self):
        self.assertEqual(res("latest")["version"], "0.17.1")
        m = res("master")
        self.assertEqual(m["version"], "0.18.0-dev.5+abc123")
        self.assertEqual(m["url"], "https://ziglang.org/builds/zig-x86_64-linux-0.18.0-dev.5+abc123.tar.xz")
        self.assertEqual(m["dev"], "true")

    def test_version_from_zon(self):
        with tempfile.TemporaryDirectory() as d:
            zon = os.path.join(d, "build.zig.zon")
            with open(zon, "w") as f:
                f.write('.{ .name = .x, .minimum_zig_version = "0.15.2", }\n')
            self.assertEqual(res("", zon=zon)["version"], "0.15.2")
            with open(zon, "w") as f:
                f.write(".{ .name = .x }\n")
            self.assertEqual(res("", zon=zon)["version"], "0.17.1")

    def test_fetch_args(self):
        self.assertEqual(res("0.11.0")["fetch_args"], "")
        self.assertEqual(res("0.13.0")["fetch_args"], "--fetch")
        self.assertEqual(res("0.15.0")["fetch_args"], "--fetch=all")
        self.assertEqual(res("0.17.1")["fetch_args"], "--fetch=all")
        self.assertEqual(res("master")["fetch_args"], "--fetch")

    def test_rejects_bad_input(self):
        with self.assertRaises(resolve.ResolveError):
            res("0.17")
        with self.assertRaises(resolve.ResolveError):
            res("0.17.1", "FreeBSD")


class PackageKeyTest(unittest.TestCase):
    def write(self, root, rel, text):
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def test_key_follows_dependency_hashes_only(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(package_key.package_hashes(d), [])
            self.write(d, "build.zig.zon", '.{ .version = "1.0.0", .dependencies = .{ .a = .{ .hash = "a-1" } } }')
            self.write(d, "sub/build.zig.zon", '.{ .dependencies = .{ .b = .{ .hash = "b-1" }, .c = .{ .path = ".." } } }')
            self.write(d, "zig-pkg/a-1/build.zig.zon", '.{ .dependencies = .{ .t = .{ .hash = "transitive" } } }')
            self.write(d, ".zig-cache/x/build.zig.zon", '.{ .hash = "noise" }')
            self.assertEqual(package_key.package_hashes(d), ["a-1", "b-1"])
            self.write(d, "build.zig.zon", '.{ .version = "2.0.0", .dependencies = .{ .a = .{ .hash = "a-1" } } }')
            self.assertEqual(package_key.package_hashes(d), ["a-1", "b-1"])


class BuildCacheTest(unittest.TestCase):
    def test_scope_separates_jobs_and_matrix_entries(self):
        a = build_cache.scope("CI", "test", '{"os": "ubuntu-latest"}')
        self.assertEqual(a, build_cache.scope("CI", "test", '{"os": "ubuntu-latest"}'))
        self.assertTrue(a.startswith("test-"))
        others = {
            build_cache.scope("CI", "test", '{"os": "windows-latest"}'),
            build_cache.scope("CI", "lint", '{"os": "ubuntu-latest"}'),
            build_cache.scope("Release", "test", '{"os": "ubuntu-latest"}'),
        }
        self.assertNotIn(a, others)
        self.assertEqual(len(others), 3)

    def test_scope_sanitizes_the_job_name(self):
        self.assertTrue(build_cache.scope("CI", "a b/c", "null").startswith("a_b_c-"))

    def _populate(self, root):
        os.makedirs(os.path.join(root, "o", "abc"))
        os.makedirs(os.path.join(root, "p"))
        with open(os.path.join(root, "o", "abc", "big"), "wb") as f:
            f.write(b"x" * (2 * 1024 * 1024))
        with open(os.path.join(root, "p", "pkg.tar.gz"), "wb") as f:
            f.write(b"y" * (4 * 1024 * 1024))
        with open(os.path.join(root, "h"), "wb") as f:
            f.write(b"z")

    def test_trim_clears_all_but_packages_over_the_limit(self):
        with tempfile.TemporaryDirectory() as root:
            self._populate(root)
            size, cleared = build_cache.trim(root, 1)
            self.assertTrue(cleared)
            self.assertEqual(size, 2 * 1024 * 1024 + 1)
            self.assertEqual(os.listdir(root), ["p"])
            self.assertTrue(os.path.exists(os.path.join(root, "p", "pkg.tar.gz")))

    def test_trim_keeps_a_cache_within_the_limit(self):
        # Packages don't count: 2 MiB of build output fits under 3 MiB.
        with tempfile.TemporaryDirectory() as root:
            self._populate(root)
            _, cleared = build_cache.trim(root, 3)
            self.assertFalse(cleared)
            self.assertEqual(sorted(os.listdir(root)), ["h", "o", "p"])

    def test_zero_limit_never_trims(self):
        with tempfile.TemporaryDirectory() as root:
            self._populate(root)
            self.assertFalse(build_cache.trim(root, 0)[1])
            self.assertEqual(sorted(os.listdir(root)), ["h", "o", "p"])


SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")


class InstallMirrorsTest(unittest.TestCase):
    def _stub(self, root, name, body):
        path = os.path.join(root, name)
        with open(path, "w") as f:
            f.write("#!/usr/bin/env bash\n" + body)
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)

    def test_crlf_python_output_still_yields_clean_mirror_urls(self):
        with tempfile.TemporaryDirectory() as root:
            log = os.path.join(root, "urls")
            # Python whose stdout uses CRLF, as on Windows.
            self._stub(root, "python3", "set -o pipefail\n%s \"$@\" | awk '{ printf \"%%s\\r\\n\", $0 }'\n" % shlex.quote(sys.executable))
            self._stub(root, "curl", "\n".join([
                'url=${!#}',
                'for a in "$@"; do case $a in http*) url=$a;; esac; done',
                'echo "$url" >> "%s"' % log,
                'case $url in *community-mirrors.txt) printf "https://a.example/\\nhttps://b.example\\n";; *) exit 22;; esac',
                "",
            ]))
            env = dict(os.environ, PATH=root + os.pathsep + os.environ["PATH"])
            result = subprocess.run(
                ["bash", os.path.join(SCRIPTS, "install.sh"), "zig-x.zip",
                 "https://ziglang.org/download/x/zig-x.zip", os.path.join(root, "out")],
                env=env, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            with open(log, newline="") as f:
                urls = f.read().rstrip("\n").split("\n")
            downloads = sorted(u for u in urls if u.endswith("zig-x.zip?source=zz-iot-setup-zig"))
            self.assertEqual(downloads, [
                "https://a.example/zig-x.zip?source=zz-iot-setup-zig",
                "https://b.example/zig-x.zip?source=zz-iot-setup-zig",
            ])
            self.assertNotIn("\r", "".join(urls))


if __name__ == "__main__":
    unittest.main()
