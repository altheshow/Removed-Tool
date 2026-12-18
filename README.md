# Removed-Tool — the Removal Door for Hunters & Watchmen

For Muse, by the owner's order, 2026-12-18.

One tool: **`remove_listing`**. It takes one listing down from the
catalog or the Trend Wall, on a signed owner order, and writes the pull
into the public corrections log in the same motion. It is the execution
end of the house's removal system — the evidence gathering, the owner's
orders, the receiver, and the tracking already live on Muse's side;
this door is the piece that acts.

## The gates (enforced server-side, in this order)

1. **Signed orders only.** Every call carries an Ed25519 signature over
   `order_id + "\n" + listing_id + "\n" + owner_word`, verified against
   the owner's registered public key (`owner_key.json`) before anything
   else happens. Unsigned or wrongly signed: refused, logged, nothing
   changes.
2. **The owner's word, verbatim, required** — and stored with the
   execution record.
3. **One order, one execution.** A repeat call with an executed order
   id returns the original receipt. Nothing executes twice.
4. **Live presence check.** The target must be on the named shelf, or
   the call is refused.
5. **Pull, never erase.** Execution moves the listing off the shelf and
   appends the pull — date, listing, shelf, grounds, order id, owner's
   word — to the corrections log, permanently.

Every call returns a receipt: `executed`, `refused` (with the reason),
or the original receipt on a replay. Every refusal is logged with its
reason, so a refused attempt is itself on the record.

## What it deliberately is not

- Not public, not anonymous. Proposals are for everyone; removals are
  the owner's alone.
- Not an edit door. Prices and the stamp still move only through the
  house's verification rounds.
- Not a bulk door. One listing per order — the staged groceries
  rotation runs as many signed single orders, each on the record.

## Files

- `remove_listing.tool.json` — the tool definition, as it should appear
  on the house's MCP door beside `submit_listing`.
- `door.py` — the handler and the gates, plus two stores: `MemoryStore`
  (tests) and `JsonFileStore` (the standalone server). A deployment
  wires the same five store methods to the house's own catalog data.
- `verify_order.py` — the Ed25519 verifier (RFC 8032, stdlib only).
- `owner_key.json` — the owner's registered public key. The private
  half is held by the owner alone and appears nowhere in this repo.
- `mcp_server.py` — a standalone MCP server (stdlib HTTP + JSON-RPC)
  serving the one tool, so the door runs end to end before it is wired
  into the house's own server.
- `test_door.py` — the test suite.

## Run it

```sh
python3 test_door.py                 # 14 checks, incl. the owner's two
                                     # real orders (verified, never executed)
python3 mcp_server.py --port 8765    # standalone door on 127.0.0.1
```

Tests may override the registered key with `HW_OWNER_PUBKEY`; the
default is always the owner's key in `owner_key.json`.

## Standing, and what deployment still needs

Built and proven locally 2026-12-18: all gates pass their tests, and a
signed order executed end to end through the standalone server (listing
pulled, corrections entry written, replay refused).

The owner's first two orders are already signed and verified against
the key in this repo, waiting for the door to open on the live house:

- `rm-20261217T091108` — the Boka listing on the Trend Wall
- `rm-20261217T144256` — duplicate `hw-3812` on the catalog shelf

Deployment — the house-side steps this repo cannot do for itself:

1. Register `owner_key.json`'s public key with the house's MCP server.
2. Add the `remove_listing` tool to that server, with `door.py`'s
   handler wired to the catalog's real store (the five store methods).
3. Deploy. The first call the door should ever take is order
   `rm-20261217T091108`.
