import { createPublicKey, verify as edVerify } from "node:crypto";
import { LISTINGS } from "@/data/listings";
import type { CorrectionEntry } from "@/data/changes";
import { db } from "@/lib/db";

/**
 * THE REMOVAL DOOR (the owner's order, Dec 17, 2026; built Dec 18).
 *
 * One tool — remove_listing — beside submit_listing on the MCP door:
 * it takes one listing down from the catalog shelf, on a signed owner
 * order, and writes the pull into the corrections log in the same
 * motion. Everything else at this door reads; this one acts, and only
 * for the owner, and only on her signed word.
 *
 * The gates, enforced here, server-side, in this order:
 *
 *   1. Signed orders only. The call carries an Ed25519 signature over
 *      order_id + "\n" + listing_id + "\n" + owner_word, verified
 *      against the owner's registered public key (below; the
 *      OWNER_PUBLIC_KEY_B64 env value, when set, replaces it). An
 *      unsigned or wrongly signed call changes nothing and is logged
 *      as a refused attempt.
 *   2. The owner's word, verbatim, is required — and stored with the
 *      execution record.
 *   3. One order, one execution. A repeat call with an executed order
 *      id returns the original execution receipt.
 *   4. Live presence check. The listing must stand on the shelf, or
 *      the call is refused.
 *   5. Pull, never erase. Execution records the pull in the removals
 *      record; the shelf every door serves is filtered by that record
 *      from the same moment, and the pull stands in the corrections
 *      log (merged into /corrections and the feed's corrections block
 *      at read time) until a rebuild folds it into data/changes.ts,
 *      the way every pull before it was written there.
 *
 * Every call returns a receipt: executed, refused (with the reason),
 * or the original receipt on a replay. Every refusal is logged with
 * its reason, so a refused attempt is itself on the record.
 *
 * The Trend Wall is served by the sister app (huntersandwatchmen.org),
 * which keeps its own shelf: an order naming the wall verifies here
 * and is refused — logged, never lost — with the reason standing in
 * the receipt, until the same door opens on that side. This door is
 * not an edit door (prices and stamps still move only through the
 * watchman rounds) and not a bulk door (one listing per order).
 */

// The owner's registered public key (Ed25519, raw, base64) — the
// public half of the keypair generated for this door on 2026-12-17.
// The private half is held by the owner alone and stands nowhere in
// this code. OWNER_PUBLIC_KEY_B64 replaces the key without a rebuild.
const OWNER_PUBLIC_KEY_B64_DEFAULT =
  "7shLSEWd37ieNMk52MjfCLlxxkYDSd+rxfzWD3q4Xvk=";

function ownerPublicKey() {
  const b64 =
    process.env.OWNER_PUBLIC_KEY_B64 || OWNER_PUBLIC_KEY_B64_DEFAULT;
  const raw = Buffer.from(b64, "base64");
  return createPublicKey({
    key: {
      kty: "OKP",
      crv: "Ed25519",
      x: raw.toString("base64url"),
    },
    format: "jwk",
  });
}

/** The signed message an order stands or falls by. */
export function orderMessage(
  orderId: string,
  listingId: string,
  ownerWord: string,
): string {
  return `${orderId}\n${listingId}\n${ownerWord}`;
}

export function verifyOwnerSignature(input: {
  order_id: string;
  listing_id: string;
  owner_word: string;
  signature: string;
}): boolean {
  try {
    return edVerify(
      null,
      Buffer.from(
        orderMessage(input.order_id, input.listing_id, input.owner_word),
        "utf8",
      ),
      ownerPublicKey(),
      Buffer.from(input.signature, "base64"),
    );
  } catch {
    return false;
  }
}

// ---------------------------------------------------------------------
// The record. Two tables in the house's Neon store, created the way
// lib/db.ts creates its own: lazily, if not exists, on first use.
// ---------------------------------------------------------------------

let schemaPromise: Promise<void> | null = null;

function ensureSchema(): Promise<void> {
  if (!schemaPromise) {
    schemaPromise = (async () => {
      const sql = await db();
      await sql`
        CREATE TABLE IF NOT EXISTS removal_orders (
          order_id text PRIMARY KEY,
          listing_id text NOT NULL,
          shelf text NOT NULL,
          owner_word text NOT NULL,
          grounds text NOT NULL,
          signature text NOT NULL,
          executed_at timestamptz NOT NULL DEFAULT now(),
          receipt jsonb NOT NULL
        )
      `;
      await sql`
        CREATE TABLE IF NOT EXISTS removal_refusals (
          id bigserial PRIMARY KEY,
          at timestamptz NOT NULL DEFAULT now(),
          order_id text,
          listing_id text,
          reason text NOT NULL
        )
      `;
    })();
  }
  return schemaPromise;
}

export interface RemovalReceipt {
  status: "executed" | "refused";
  listing_id: string;
  shelf: string;
  order_id: string;
  reason?: string;
  executed_at?: string;
  corrections_entry?: CorrectionEntry;
  replay?: boolean;
}

function correctionsEntryFor(input: {
  listing_id: string;
  grounds: string;
  order_id: string;
  owner_word: string;
  executed_at: string;
}): CorrectionEntry {
  const listing = LISTINGS.find((l) => l.id === input.listing_id);
  const name = listing ? ` (${listing.name})` : "";
  return {
    date: input.executed_at,
    kind: "pull",
    listing_ids: [input.listing_id],
    what: `Listing ${input.listing_id}${name} pulled from the catalog shelf.`,
    why: `${input.grounds} Owner's word: “${input.owner_word}”`,
    record: `Removal order ${input.order_id}, executed at the MCP removal door on the owner's signed order; the order and its receipt stand in the removals record.`,
  };
}

// ---------------------------------------------------------------------
// The standing pulls, as this instance knows them. The enriched shelf
// (lib/mcp-shelf.ts) filters by this set; the epoch bump makes a shelf
// baked before an execution rebuild on its next read.
// ---------------------------------------------------------------------

let removedIds = new Set<string>();
let removedAt = 0;
let epoch = 0;
const REMOVED_TTL_MS = 60_000;

export function removalEpoch(): number {
  return epoch;
}

export function removedCatalogIdsSync(): ReadonlySet<string> {
  return removedIds;
}

export async function refreshRemovedIds(): Promise<void> {
  if (Date.now() - removedAt < REMOVED_TTL_MS) return;
  try {
    await ensureSchema();
    const sql = await db();
    const rows = await sql`
      SELECT listing_id FROM removal_orders WHERE shelf = 'catalog'
    `;
    const next = new Set(rows.map((r) => String(r.listing_id)));
    if (next.size !== removedIds.size) epoch += 1;
    removedIds = next;
    removedAt = Date.now();
  } catch {
    // The record unreachable: serve the shelf as it stands rather
    // than fail a read. A pull delayed is a pull still recorded.
  }
}

// ---------------------------------------------------------------------
// The handler.
// ---------------------------------------------------------------------

function str(v: unknown): string {
  return typeof v === "string" ? v : "";
}

async function refuse(
  call: { listing_id: string; shelf: string; order_id: string },
  reason: string,
): Promise<RemovalReceipt> {
  try {
    await ensureSchema();
    const sql = await db();
    await sql`
      INSERT INTO removal_refusals (order_id, listing_id, reason)
      VALUES (${call.order_id || null}, ${call.listing_id || null}, ${reason})
    `;
  } catch {
    // A refusal is returned even when its log line cannot be written.
  }
  return {
    status: "refused",
    reason,
    listing_id: call.listing_id,
    shelf: call.shelf,
    order_id: call.order_id,
  };
}

export async function handleRemoveListing(
  rawArgs: unknown,
): Promise<RemovalReceipt> {
  const args = (
    rawArgs && typeof rawArgs === "object" ? rawArgs : {}
  ) as Record<string, unknown>;
  const inner = (args.catalog ?? args) as Record<string, unknown>;
  const call = {
    listing_id: str(inner.listing_id),
    shelf: str(inner.shelf),
    order_id: str(inner.order_id),
    owner_word: str(inner.owner_word),
    grounds: str(inner.grounds),
    signature: str(inner.signature),
  };

  // 1. Signed orders only.
  if (
    !call.order_id ||
    !call.listing_id ||
    !verifyOwnerSignature(call)
  ) {
    return refuse(call, "signature");
  }
  // 2. The owner's word, verbatim, required.
  if (!call.owner_word.trim()) {
    return refuse(call, "no owner word");
  }
  if (call.shelf !== "catalog" && call.shelf !== "wall") {
    return refuse(call, "unknown shelf");
  }

  await ensureSchema();
  const sql = await db();

  // 3. One order, one execution.
  const prior = await sql`
    SELECT receipt FROM removal_orders WHERE order_id = ${call.order_id}
  `;
  if (prior.length > 0) {
    const receipt = prior[0].receipt as RemovalReceipt;
    return { ...receipt, replay: true };
  }

  // The Wall's shelf stands in the sister app; its door opens there.
  if (call.shelf === "wall") {
    return refuse(
      call,
      "shelf served by the sister app — the order is on the record and " +
        "executes when this door opens on the wall's side",
    );
  }

  // 4. Live presence check.
  await refreshRemovedIds();
  const onShelf =
    LISTINGS.some((l) => l.id === call.listing_id) &&
    !removedIds.has(call.listing_id);
  if (!onShelf) {
    return refuse(call, "target not present");
  }

  // 5. Execute: pull, never erase.
  const executed_at = new Date().toISOString();
  const entry = correctionsEntryFor({ ...call, executed_at });
  const receipt: RemovalReceipt = {
    status: "executed",
    listing_id: call.listing_id,
    shelf: call.shelf,
    order_id: call.order_id,
    executed_at,
    corrections_entry: entry,
  };
  await sql`
    INSERT INTO removal_orders
      (order_id, listing_id, shelf, owner_word, grounds, signature,
       executed_at, receipt)
    VALUES (${call.order_id}, ${call.listing_id}, ${call.shelf},
            ${call.owner_word}, ${call.grounds}, ${call.signature},
            ${executed_at}, ${JSON.stringify(receipt)})
    ON CONFLICT (order_id) DO NOTHING
  `;
  removedIds = new Set(removedIds).add(call.listing_id);
  removedAt = Date.now();
  epoch += 1;
  return receipt;
}

/** Executed pulls, as corrections-log entries, newest first. */
export async function executedRemovalCorrections(): Promise<
  CorrectionEntry[]
> {
  try {
    await ensureSchema();
    const sql = await db();
    const rows = await sql`
      SELECT receipt FROM removal_orders ORDER BY executed_at DESC
    `;
    return rows
      .map((r) => (r.receipt as RemovalReceipt).corrections_entry)
      .filter((e): e is CorrectionEntry => Boolean(e));
  } catch {
    return [];
  }
}
