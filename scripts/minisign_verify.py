#!/usr/bin/env python3
"""Verify a minisign signature with no dependencies beyond the standard library.

Usage: minisign_verify.py PUBLIC_KEY FILE SIGNATURE_FILE EXPECTED_NAME

Checks the Ed25519 signature over FILE (prehashed with BLAKE2b-512 for the
"ED" algorithm, raw for legacy "Ed"), the global signature over the trusted
comment, and that the trusted comment names EXPECTED_NAME, so a valid
signature for a different file is rejected. Exits 0 when all hold.
"""

import base64
import hashlib
import sys

# Ed25519 verification, after the reference code in RFC 8032, section 6.
P = 2**255 - 19
Q = 2**252 + 27742317777372353535851937790883648493


def _inv(x):
    return pow(x, P - 2, P)


D = -121665 * _inv(121666) % P
SQRT_M1 = pow(2, (P - 1) // 4, P)


def _add(a, b):
    ca = (a[1] - a[0]) * (b[1] - b[0]) % P
    cb = (a[1] + a[0]) * (b[1] + b[0]) % P
    cc = 2 * a[3] * b[3] * D % P
    cd = 2 * a[2] * b[2] % P
    e, f, g, h = cb - ca, cd - cc, cd + cc, cb + ca
    return (e * f, g * h, f * g, e * h)


def _mul(s, pt):
    acc = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            acc = _add(acc, pt)
        pt = _add(pt, pt)
        s >>= 1
    return acc


def _equal(a, b):
    return (a[0] * b[2] - b[0] * a[2]) % P == 0 and (a[1] * b[2] - b[1] * a[2]) % P == 0


def _recover_x(y, sign):
    if y >= P:
        return None
    x2 = (y * y - 1) * _inv(D * y * y + 1)
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (P + 3) // 8, P)
    if (x * x - x2) % P != 0:
        x = x * SQRT_M1 % P
    if (x * x - x2) % P != 0:
        return None
    if (x & 1) != sign:
        x = P - x
    return x


def _decompress(s):
    if len(s) != 32:
        return None
    y = int.from_bytes(s, "little")
    sign = y >> 255
    y &= (1 << 255) - 1
    x = _recover_x(y, sign)
    if x is None:
        return None
    return (x, y, 1, x * y % P)


_GY = 4 * _inv(5) % P
_GX = _recover_x(_GY, 0)
BASE = (_GX, _GY, 1, _GX * _GY % P)


def ed25519_verify(public, msg, sig):
    if len(public) != 32 or len(sig) != 64:
        return False
    a = _decompress(public)
    r = _decompress(sig[:32])
    if a is None or r is None:
        return False
    s = int.from_bytes(sig[32:], "little")
    if s >= Q:
        return False
    h = int.from_bytes(hashlib.sha512(sig[:32] + public + msg).digest(), "little") % Q
    return _equal(_mul(s, BASE), _add(r, _mul(h, a)))


class VerifyError(Exception):
    pass


def verify(public_key_b64, data, signature_text, expected_name):
    key = base64.b64decode(public_key_b64)
    if len(key) != 42 or key[:2] != b"Ed":
        raise VerifyError("malformed public key")
    key_id, public = key[2:10], key[10:]

    lines = signature_text.splitlines()
    if len(lines) < 4 or not lines[0].startswith("untrusted comment:"):
        raise VerifyError("malformed signature file")
    sig = base64.b64decode(lines[1])
    prefix = "trusted comment: "
    if len(sig) != 74 or not lines[2].startswith(prefix):
        raise VerifyError("malformed signature file")
    algorithm, sig_key_id, signature = sig[:2], sig[2:10], sig[10:]
    if sig_key_id != key_id:
        raise VerifyError("signed by a different key")
    if algorithm == b"ED":
        message = hashlib.blake2b(data, digest_size=64).digest()
    elif algorithm == b"Ed":
        message = data
    else:
        raise VerifyError("unknown signature algorithm")
    if not ed25519_verify(public, message, signature):
        raise VerifyError("signature does not match the file")

    trusted = lines[2][len(prefix):]
    global_sig = base64.b64decode(lines[3])
    if not ed25519_verify(public, signature + trusted.encode(), global_sig):
        raise VerifyError("trusted comment is not signed")
    if ("file:" + expected_name) not in trusted.split("\t"):
        raise VerifyError("signature is for another file: " + trusted)


def main(argv):
    if len(argv) != 5:
        sys.stderr.write(__doc__)
        return 2
    public_key, path, sig_path, expected_name = argv[1:]
    with open(path, "rb") as f:
        data = f.read()
    with open(sig_path, "r", encoding="utf-8") as f:
        signature_text = f.read()
    try:
        verify(public_key, data, signature_text, expected_name)
    except (VerifyError, ValueError) as e:
        sys.stderr.write("minisign: %s\n" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
