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

**Later the same night: the door was integrated into the catalog's own
source** — recovered from the live production deployment, which
carries the full Next.js source. The tool now stands in the house's MCP
route, wired to the house's Neon store, with the shelf and the
corrections log honoring an executed pull from the moment it lands.
The whole app typechecks clean with the door in, and the door's
verification code accepts both of the owner's real signed orders.
Details: `catalog-integration/INTEGRATION.md`.

The owner's first two orders are already signed and verified against
the key in this repo, waiting for the door to open on the live house:

- `rm-20261217T091108` — the Boka listing on the Trend Wall (executes
  when the same door opens in the wall's sister app; at the catalog
  door it verifies and is logged, never lost)
- `rm-20261217T144256` — duplicate `hw-3812` on the catalog shelf (its
  path through this door is complete)

Deployment — what remains:

1. A Vercel token held in the vault (the card route), so deploys do
   not depend on chat-carried tokens.
2. A preview deployment of the integrated source, proven with a
   fixture order under a throwaway key.
3. Production on the owner's word. The first production call is
   `rm-20261217T144256`.
