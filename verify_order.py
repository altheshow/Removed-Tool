#!/usr/bin/env python3
"""Reference check for the removal door: verify an owner order's Ed25519
signature. Stdlib-only (hashlib), implementing RFC 8032 verification so
the logic ports into any stack. The house registers the OWNER's public
key; orders signed by anything else are refused before any other step.

Message signed: order_id + "\\n" + listing_id + "\\n" + owner_word (UTF-8).
"""

import base64
import hashlib

# Ed25519 constants (RFC 8032)
q = 2**255 - 19
l = 2**252 + 27742317777372353535851937790883648493
d = -121665 * pow(121666, q - 2, q) % q


def _sha512(b):
    return hashlib.sha512(b).digest()


def _decode_point(B):
    bits = int.from_bytes(B, "little")
    x_sign = (bits >> 255) & 1
    y = bits & (2**255 - 1)
    x2 = (y * y - 1) * pow(d * y * y + 1, q - 2, q) % q
    x = pow(x2, (q + 3) // 8, q)
    if (x * x - x2) % q != 0:
        x = x * pow(2, (q - 1) // 4, q) % q
    if (x * x - x2) % q != 0:
        raise ValueError("not a valid point")
    if x & 1 != x_sign:
        x = q - x
    return (x, y)


def _add(P, Q):
    x1, y1 = P
    x2, y2 = Q
    t = d * x1 * x2 * y1 * y2 % q
    x3 = (x1 * y2 + x2 * y1) * pow(1 + t, q - 2, q) % q
    y3 = (y1 * y2 + x1 * x2) * pow(1 - t, q - 2, q) % q
    return (x3, y3)


def _mul(P, n):
    Q = (0, 1)
    while n:
        if n & 1:
            Q = _add(Q, P)
        P = _add(P, P)
        n >>= 1
    return Q


def _encode_point(P):
    x, y = P
    bits = y | ((x & 1) << 255)
    return bits.to_bytes(32, "little")


B = _decode_point(bytes.fromhex(
    "5866666666666666666666666666666666666666666666666666666666666666"))


def verify(public_key_b64: str, signature_b64: str, order_id: str,
           listing_id: str, owner_word: str) -> bool:
    """True only when the signature is the owner's, over this exact order."""
    try:
        pk = base64.b64decode(public_key_b64)
        sig = base64.b64decode(signature_b64)
        if len(pk) != 32 or len(sig) != 64:
            return False
        message = f"{order_id}\n{listing_id}\n{owner_word}".encode()
        A = _decode_point(pk)
        R = _decode_point(sig[:32])
        S = int.from_bytes(sig[32:], "little")
        if S >= l:
            return False
        h = int.from_bytes(_sha512(sig[:32] + pk + message), "little") % l
        return _mul(B, S) == _add(R, _mul(A, h))
    except Exception:
        return False
