# The door, integrated into the catalog's own source

Built 2026-12-18, from the catalog source recovered out of the live
production deployment (dpl_18dhU1zhxCigXAFoyQ2v44BsRDut — the
deployment itself carries the full Next.js source under `src/`).

## What changed in the catalog app

- **`src/lib/removal-door.ts`** (new; a copy stands in this folder) —
  the handler and the gates, in the house's own patterns: Ed25519
  verification by node:crypto the way `lib/whisper-verify.ts` checks
  the house key, records in the house's Neon store the way `lib/db.ts`
  keeps its tables (lazily, if-not-exists). Two tables:
  `removal_orders` (one row per executed order, receipt included) and
  `removal_refusals` (every refused attempt, with its reason). The
  owner's registered public key stands in the file;
  `OWNER_PUBLIC_KEY_B64` replaces it without a rebuild.
- **`src/app/api/mcp/route.ts`** — `remove_listing` added to the tool
  list (annotated: not read-only, destructive, idempotent, not
  open-world), capped like the submission door, and intercepted before
  the shelf bundle: the door verifies and acts on the record directly.
  Every other tool first refreshes the standing pulls, so the shelf it
  reads already honors them. The door's header comment now names the
  one owner-gated exception to its read-only law.
- **`src/lib/mcp-shelf.ts`** — the enriched shelf filters out listings
  with an executed removal, and rebuilds when the removal epoch moves:
  a pull stands at this door from the moment it executes.
- **`src/app/corrections/page.tsx`** — the page is dynamic and now
  merges executed door pulls into the log it prints, newest first,
  from the same moment. A rebuild folds them into the baked record in
  `data/changes.ts` — and the listing out of `data/listings.ts` — the
  way every pull before them was written; the feed's baked corrections
  block picks the entry up at that same fold-in.

## The Wall

The Trend Wall's shelf stands in the sister app, which keeps its own
record. An order naming the wall verifies at this door and is refused —
logged, never lost — with the reason in the receipt, until the same
door opens on that side. Order `rm-20261217T091108` (Boka) is that
case. Order `rm-20261217T144256` (hw-3812) is a catalog order and its
path through this door is complete.

## Proven

- The whole catalog app typechecks clean with the door in
  (`tsc --noEmit`, exit 0).
- The door's exact verification code accepts both of the owner's real
  signed orders and refuses a tampered one (Node, JWK key built from
  the registered public key).
- The standalone door in this repo passes its 14-check suite.

## What deployment still needs

1. A Vercel token that lives in the vault (the card route) — tonight's
   working token was chat-carried and deleted by the owner, by design.
2. Deploy the integrated source as a **preview** first; call the door
   on the preview with a fixture order signed by a throwaway key
   (`OWNER_PUBLIC_KEY_B64` set on the preview only) and watch a fixture
   listing come off the preview shelf.
3. Promote to production on the owner's word. The first production
   call is `rm-20261217T144256` (hw-3812); the Boka order follows when
   the wall-side door opens.
