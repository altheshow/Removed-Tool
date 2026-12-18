#!/usr/bin/env python3
"""Tests for the Removal Door. Run: python3 test_door.py

Covers the spec's gates end to end with a throwaway keypair, and —
verify only, never executed — the owner's two real signed orders
against the registered owner key.
"""
import base64
import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify_order as V
from door import RemovalDoor, MemoryStore

# --- a throwaway keypair + RFC 8032 signing, for fixtures only ---------
SEED = hashlib.sha256(b"removed-tool test seed - not a real key").digest()
_h = hashlib.sha512(SEED).digest()
_a = bytearray(_h[:32])
_a[0] &= 248
_a[31] &= 63
_a[31] |= 64
A_INT = int.from_bytes(_a, "little")
PREFIX = _h[32:]
TEST_PUB = base64.b64encode(V._encode_point(V._mul(V.B, A_INT))).decode()
A_BYTES = base64.b64decode(TEST_PUB)


def sign(order_id, listing_id, owner_word):
    message = f"{order_id}\n{listing_id}\n{owner_word}".encode()
    r = int.from_bytes(hashlib.sha512(PREFIX + message).digest(),
                       "little") % V.l
    R = V._encode_point(V._mul(V.B, r))
    k = int.from_bytes(hashlib.sha512(R + A_BYTES + message).digest(),
                       "little") % V.l
    S = (r + k * A_INT) % V.l
    return base64.b64encode(R + S.to_bytes(32, "little")).decode()


def call(order_id, listing_id, owner_word, shelf="catalog",
         grounds="test grounds", signature=None):
    return {
        "listing_id": listing_id, "shelf": shelf, "order_id": order_id,
        "owner_word": owner_word, "grounds": grounds,
        "signature": signature if signature is not None
        else sign(order_id, listing_id, owner_word),
    }


passed = []


def check(name, condition):
    assert condition, f"FAILED: {name}"
    passed.append(name)
    print(f"  ok — {name}")


# --- the owner's real orders: verification only -------------------------
print("owner's real orders (verify only):")
real = Path.home() / ("workspace/goals/hunters-watchmen-grow-the-honest-"
                      "catalog-to-500-000-products/hidden_files/"
                      "signed-removal-orders.json")
if real.exists():
    owner_pub = json.loads((HERE / "owner_key.json").read_text())[
        "public_key_b64"]
    for order in json.loads(real.read_text()):
        ok = V.verify(owner_pub, order["signature_b64"], order["order_id"],
                      order["listing_id"], order["owner_word"])
        check(f"{order['order_id']} verifies against the owner key", ok)
else:
    print("  (signed orders file not present here — skipped)")

# --- fixture door --------------------------------------------------------
store = MemoryStore({
    "catalog": {"hw-test-1": {"id": "hw-test-1", "name": "Fixture Candle"}},
    "wall": {"tw-test-1": {"id": "tw-test-1", "name": "Fixture Paste"}},
})
door = RemovalDoor(store, public_key_b64=TEST_PUB)

print("the gates:")
r = door.handle(call("rm-test-001", "hw-test-1", "Pull it"))
check("valid signed order executes", r["status"] == "executed")
check("listing is off the shelf", store.get_listing("catalog", "hw-test-1") is None)
check("corrections entry carries the owner's word verbatim",
      store.corrections[0]["owner_word"] == "Pull it"
      and store.corrections[0]["action"] == "pulled")

r2 = door.handle(call("rm-test-001", "hw-test-1", "Pull it"))
check("replay returns the original receipt",
      r2["status"] == "executed" and r2.get("replay") is True
      and r2["executed_at"] == r["executed_at"])
check("replay does not execute twice", len(store.corrections) == 1)

r = door.handle(call("rm-test-002", "tw-test-1", "Pull it", shelf="wall",
                     signature=sign("rm-test-002", "tw-test-1", "tampered")))
check("tampered owner's word refused on signature",
      r["status"] == "refused" and r["reason"] == "signature")
check("refused target stays on the shelf",
      store.get_listing("wall", "tw-test-1") is not None)

r = door.handle(call("rm-test-003", "tw-test-1", "Pull it", shelf="wall",
                     signature=""))
check("unsigned order refused",
      r["status"] == "refused" and r["reason"] == "signature")

r = door.handle(call("rm-test-004", "hw-not-there", "Pull it"))
check("absent target refused",
      r["status"] == "refused" and r["reason"] == "target not present")

r = door.handle(call("rm-test-005", "tw-test-1", "", shelf="wall"))
check("empty owner's word refused",
      r["status"] == "refused" and r["reason"] == "no owner word")

r = door.handle(call("rm-test-006", "tw-test-1", "Pull it", shelf="wall"))
check("wall pull executes", r["status"] == "executed"
      and store.get_listing("wall", "tw-test-1") is None)
check("every refusal was logged", len(store.refusals) == 4)

print(f"\n{len(passed)} checks passed.")
