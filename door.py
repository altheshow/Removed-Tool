#!/usr/bin/env python3
"""The Removal Door — Hunters & Watchmen.

One tool, `remove_listing`: pull one listing from the catalog or the
Trend Wall, on a signed owner order, and write the pull into the public
corrections log in the same motion.

The gates, enforced here server-side, in this order (from the build spec,
2026-12-17):

  1. Signed orders only. The Ed25519 signature over
     order_id + "\\n" + listing_id + "\\n" + owner_word must verify
     against the owner's registered public key (owner_key.json, or the
     HW_OWNER_PUBKEY environment override used by tests). An unsigned or
     wrongly signed call changes nothing and is logged as refused.
  2. The owner's word, verbatim, is required and stored with the record.
  3. One order, one execution. A repeat call with an executed order id
     returns the original execution receipt; nothing executes twice.
  4. Live presence check. The target must actually be on the named
     shelf, or the call is refused.
  5. Pull, never erase. Execution moves the listing off the shelf and
     appends the pull — date, listing, shelf, grounds, order id, owner's
     word — to the corrections log, permanently.

Every call returns a receipt: executed, refused (with the reason), or
the original receipt on a replay. Every refusal is logged with its
reason, so a refused attempt is itself on the record.

The door is deliberately not an edit door and not a bulk door: prices
and the stamp stay with the house's verification rounds; one listing
per order.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from verify_order import verify

HERE = Path(__file__).resolve().parent


def registered_public_key() -> str:
    override = os.environ.get("HW_OWNER_PUBKEY")
    if override:
        return override.strip()
    data = json.loads((HERE / "owner_key.json").read_text())
    return data["public_key_b64"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class RemovalDoor:
    """The handler. `store` supplies the shelf and the record; see the
    store classes below for the interface the house's deployment wires
    to its own catalog data."""

    def __init__(self, store, public_key_b64=None):
        self.store = store
        self.public_key_b64 = public_key_b64 or registered_public_key()

    def handle(self, call: dict) -> dict:
        listing_id = call.get("listing_id", "")
        shelf = call.get("shelf", "")
        order_id = call.get("order_id", "")
        owner_word = call.get("owner_word", "")
        grounds = call.get("grounds", "")
        signature = call.get("signature", "")

        # 1. Signed orders only.
        if not verify(self.public_key_b64, signature, order_id,
                      listing_id, owner_word):
            return self._refuse(call, "signature")
        # 2. The owner's word, verbatim, required.
        if not owner_word.strip():
            return self._refuse(call, "no owner word")
        if shelf not in ("catalog", "wall"):
            return self._refuse(call, "unknown shelf")
        # 3. One order, one execution.
        prior = self.store.get_execution(order_id)
        if prior is not None:
            receipt = dict(prior)
            receipt["replay"] = True
            return receipt
        # 4. Live presence check.
        if self.store.get_listing(shelf, listing_id) is None:
            return self._refuse(call, "target not present")
        # 5. Execute: pull, never erase.
        entry = {
            "date": _now(),
            "listing_id": listing_id,
            "shelf": shelf,
            "action": "pulled",
            "grounds": grounds,
            "order_id": order_id,
            "owner_word": owner_word,
        }
        self.store.pull(shelf, listing_id, entry)
        receipt = {
            "status": "executed",
            "listing_id": listing_id,
            "shelf": shelf,
            "order_id": order_id,
            "executed_at": entry["date"],
            "corrections_entry": entry,
        }
        self.store.record_execution(order_id, receipt)
        return receipt

    def _refuse(self, call: dict, reason: str) -> dict:
        receipt = {
            "status": "refused",
            "reason": reason,
            "listing_id": call.get("listing_id", ""),
            "shelf": call.get("shelf", ""),
            "order_id": call.get("order_id", ""),
            "refused_at": _now(),
        }
        self.store.log_refusal(receipt)
        return receipt


class MemoryStore:
    """In-memory store for tests and demonstrations."""

    def __init__(self, shelves=None):
        self.shelves = shelves or {"catalog": {}, "wall": {}}
        self.corrections = []
        self.executions = {}
        self.refusals = []

    def get_listing(self, shelf, listing_id):
        return self.shelves.get(shelf, {}).get(listing_id)

    def pull(self, shelf, listing_id, corrections_entry):
        self.shelves[shelf].pop(listing_id, None)
        self.corrections.append(corrections_entry)

    def get_execution(self, order_id):
        return self.executions.get(order_id)

    def record_execution(self, order_id, receipt):
        self.executions[order_id] = receipt

    def log_refusal(self, receipt):
        self.refusals.append(receipt)


class JsonFileStore:
    """File-backed store for the standalone server: one JSON file per
    record in a data directory. At deployment, the house replaces this
    with its own catalog tables behind the same five methods."""

    FILES = {"catalog": "catalog.json", "wall": "wall.json"}

    def __init__(self, data_dir):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self._init_file("corrections.json", [])
        self._init_file("executions.json", {})
        self._init_file("refusals.json", [])
        for name in self.FILES.values():
            self._init_file(name, {})

    def _init_file(self, name, default):
        p = self.dir / name
        if not p.exists():
            p.write_text(json.dumps(default))

    def _read(self, name):
        return json.loads((self.dir / name).read_text())

    def _write(self, name, data):
        (self.dir / name).write_text(json.dumps(data, indent=1))

    def get_listing(self, shelf, listing_id):
        return self._read(self.FILES[shelf]).get(listing_id)

    def pull(self, shelf, listing_id, corrections_entry):
        shelf_data = self._read(self.FILES[shelf])
        shelf_data.pop(listing_id, None)
        self._write(self.FILES[shelf], shelf_data)
        corrections = self._read("corrections.json")
        corrections.append(corrections_entry)
        self._write("corrections.json", corrections)

    def get_execution(self, order_id):
        return self._read("executions.json").get(order_id)

    def record_execution(self, order_id, receipt):
        executions = self._read("executions.json")
        executions[order_id] = receipt
        self._write("executions.json", executions)

    def log_refusal(self, receipt):
        refusals = self._read("refusals.json")
        refusals.append(receipt)
        self._write("refusals.json", refusals)
