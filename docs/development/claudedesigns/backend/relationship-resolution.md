# Backend: Relationship Resolution

- **Status:** Agreed (from `backend-graphing-design.md` v3, behavior section 3). Course traceability note updated 2026-11-17; no rule changed. Updated 2026-12-09 (user decisions, found in testing): R1 and R2a read typed Gift Card history rows, including Online Order rows and the marked activation row (BD40); Online Order payments prefill history on an incomplete Gift Card (BD41); 3.7 rewritten. Second update 2026-12-09: an order row's store prefills `pickup_store_number`, and BD41's row takes the order's pickup store. Third update 2026-12-09 (found in testing): one edge per related pair in either direction (BD43, 3.9 and 3.11 amended).
- **Scope:** The pure function in `services/relationship_service.py` that takes every saved document of one investigation and produces placeholders (incomplete nodes), links, and `referenced_by`. Covers reference rules R1–R6, partial-reference matching for transactions, exact / ambiguous / zero-match outcomes, placeholder creation, IDs and prefill, promotion, edge merging and status, determinism, and the single place amounts are sign-flipped.
- **Master plan:** [../master-plan.md](../master-plan.md) (BD25 sign convention, B13 card masking)
- **Related:** [data-model.md](data-model.md) (key tuple, BD1, BD26), [graph-output.md](graph-output.md) (turns the resolution into Cytoscape elements), [api.md](api.md) (`referenced_by`, placeholder 409 rules), [persistence.md](persistence.md)

## Non-goals
- Links based on store number, register, date or amount alone (for example "same store"). Only the reference fields in R1 to R6 create edges.
- Flagging details that disagree between two documents, for example a history entry dated 01-02-2026 pointing at a transaction dated 01-03-2026 (BD19). Note that with composite matching, a disagreeing date or store simply doesn't match (3.3).

## Decisions
| # | Decision | Rationale | Alternatives considered |
|---|---|---|---|
| B4 | **Incomplete nodes are derived, not stored.** On every read, references that match no saved document become placeholders in the response. Nothing is written to the database for placeholders | Placeholders can never fall out of sync. Orphaned placeholders vanish by themselves, deleted referenced documents show as incomplete again (D15), and promotion is simply saving a matching document | Stored placeholder rows |
| B5 | A node is **incomplete** only when it is a placeholder. An edge is **incomplete** when either end is a placeholder **or** the edge came from an ambiguous match (BD15) | Simple and testable. Reuses the existing dashed edge style, so the UI doesn't change | One-sided references also count as incomplete (rejected, BD18) |
| B11 | Relationship resolution is a **pure function** in `services/` that works on the whole investigation in memory | Easy to read and test without a database. Investigations are small | SQL joins |
| BD2 | **In a reference, a blank or absent component is a wildcard ("not known"), not `""`.** For example, a Gift Card history row (activation or not) with no store number matches a transaction at any store | References often hold less detail than the transaction itself (no register number ever). If a blank meant `""`, most references could never match a transaction that has a register number | Treat blanks in references as `""` (most activations and history entries would never connect) |
| BD3 | A reference matches a candidate transaction when every component the reference **knows** is equal to the candidate's value. One match links normally. Zero matches creates or joins a placeholder. Two or more matches links to **every** candidate with `match: "ambiguous"` | It never errors, never hides a possible connection, and stays visibly uncertain (dashed edge) until the agent adds detail | Link to none and create a placeholder (makes a fake node next to real ones); pick one candidate (silently wrong) |
| BD6 | Edge kinds and directions follow table 3.2 (`activated`, `used_in`, `related`) | Accepted default (OQ-4) | — |
| BD14 | A placeholder's **single-value fields** (such as `time`) are prefilled only when every reference attached to it agrees. Its **repeatable rows** (payments, history entries) get one derived row per qualifying reference, with amounts sign-flipped per BD25 (3.7) | Accepted assumption A5, extended in v3 so the sign convention also applies to prefilled rows | First reference wins; never prefill amounts (v2) |
| BD15 | An ambiguous edge has `status: "incomplete"` and `match: "ambiguous"`, so it is drawn dashed with the existing incomplete-edge style. There is no separate ambiguous style (user decision, v3) | No UI change is needed. The `ambiguous` class stays in the data in case a style is wanted later | A distinct ambiguous style; a new status value |
| BD18 | Completeness depends only on node existence and match quality. One-sided references are recorded in the edge's `refs` but don't change its status | Accepted default (OQ-5) | An `unconfirmed` status |
| BD19 | No checking for conflicting details in v1 | Accepted default (OQ-6) | — |
| BD40 | **Resolving typed history rows** (BD38, BD39). The history row marked `activation: true` is the card's **activation link** (R1): Transaction → Gift Card, or Online Order → Gift Card, kind `activated`. **Every other row** is a `used_in` link (R2a): Gift Card → Transaction, or Gift Card → Online Order. Transaction rows match as before (3.3). **Order rows match by `order_number` only**, a single-number lookup that is never ambiguous; an order row's date, time and store are not used for matching. An unknown order number creates or joins an incomplete Online Order placeholder (3.5), prefilled per 3.7. Links between the same two documents become one edge (BD43, 3.9) *(amended 2026-12-09: was "Links between the same pair with the same kind merge into one edge")* | Found in testing: online orders must be able to appear in a card's history and be its activation (user decision 2026-12-09). Reuses the existing rules, so the graph and edge styles don't change | Separate rule IDs for order rows; matching order rows on number and date |
| BD41 | **An Online Order's gift card payment prefills a history row on an incomplete Gift Card** (R3), the same way a Transaction's gift card payment does (R2b): one `online_order` row, sign flipped, whose store is the order's `pickup_store_number` (blank if it has none) (3.7). This replaces the old 3.7 "none (history rows can only reference transactions, BD17)" | Now that history can hold order rows (BD38), the two payment directions behave the same (user decision 2026-12-09) | Keep no prefill from order payments |
| BD43 | **One edge per related pair.** All links between the same two documents, **in either direction and of any kind**, become **one** edge. Its `kind` is the highest-priority kind present, **`activated` > `used_in` > `related`**, and its direction is that kind's direction from table 3.2. Rules in 3.9. Links themselves and `referenced_by` (3.11) are unchanged; only the drawn edges collapse | Found in testing: a Transaction that activated a card and also paid with it drew two lines between the same nodes (T→X `activated` and X→T `used_in`) (user decision 2026-12-09). In practice only `activated` and `used_in` meet head-on, but the rule is general | Merge only same `(source, target, kind)` (the old 3.9); draw both edges with a curve style |

## 3. Behavior
Input: all saved documents of one investigation. Output: placeholders, links, and `referenced_by`.

3.1 **Index the saved documents:** `card_by_number` and `order_by_number` (dictionaries keyed by number); `txns_by_number` (a dictionary from `transaction_number` to the list of saved Transactions with that number).

3.2 **Reference rules.** Each rule produces a reference `(source document, target type, known components, kind, ref)`.

| Rule | Reference field(s) | Target | Known components of the reference | Edge direction | `kind` | `ref` |
|---|---|---|---|---|---|---|
| R1 (transaction row) | Gift Card `history[i]` with `activation: true` and `type: "transaction"`: `.transaction_number`, `.date`, `.store_number` | Transaction | number, date, and store if not blank | Transaction → Gift Card | `activated` | `gift_card_activation` |
| R1 (order row) | Gift Card `history[i]` with `activation: true` and `type: "online_order"`: `.order_number` | Online Order | number | Online Order → Gift Card | `activated` | `gift_card_activation` |
| R2a (transaction row) | Gift Card `history[i]` with `activation: false` and `type: "transaction"`: `.transaction_number`, `.date`, `.store_number` | Transaction | number, date, and store if not blank | Gift Card → Transaction | `used_in` | `gift_card_history` |
| R2a (order row) | Gift Card `history[i]` with `activation: false` and `type: "online_order"`: `.order_number` | Online Order | number | Gift Card → Online Order | `used_in` | `gift_card_history` |
| R2b | Transaction `payments[i].gift_card_number` | Gift Card | number | Gift Card → Transaction | `used_in` | `payment` |
| R3 | Online Order `payments[i].gift_card_number` | Gift Card | number | Gift Card → Online Order | `used_in` | `payment` |
| R4 | Misc `payments[i].gift_card_number` | Gift Card | number | Gift Card → Misc | `used_in` | `payment` |
| R5 | Misc `transaction_number` | Transaction | number only | Misc → Transaction | `related` | `misc_reference` |
| R6 | Misc `order_number` | Online Order | number | Misc → Online Order | `related` | `misc_reference` |

No reference ever knows a register number. Gift Card and Online Order references (including order history rows, BD40) are single-number lookups: a match or a placeholder, never ambiguous. A saved Gift Card always has exactly one R1 reference (BD39).

3.3 **Matching a Transaction reference** against a candidate (a saved Transaction, or a placeholder, see 3.5). A candidate matches when, **for every component the reference knows**, the candidate has that component and the values are exactly equal. Components the reference doesn't know are ignored (BD2).

Saved candidates always have a store number (BD26), and a blank register is `""` (BD1). References never know a register, so the register never affects matching. It only affects uniqueness. A reference with no store matches a transaction at any store.

Examples. Saved transactions: A = `(00482913, 2026-03-14, "042", "003")`, B = `(00482913, 2026-03-14, "042", "007")`, C = `(00482913, 2026-03-14, "051", "")`, D = `(00482913, 2026-04-02, "042", "")`.

| Reference | Known | Matches | Result |
|---|---|---|---|
| Activation row `00482913`, 2026-04-02, store 042 | n, d, s | D | exact link to D |
| History `00482913`, 2026-03-14, store 051 | n, d, s | C | exact link to C |
| History `00482913`, 2026-03-14, store 042 | n, d, s | A, B | ambiguous links to A and B |
| History `00482913`, 2026-03-14, no store | n, d | A, B, C | ambiguous links to A, B and C |
| History `00482913`, 2026-05-01, store 042 | n, d, s | none | placeholder `(00482913, 2026-05-01, "042", ?)` |
| History `00482913`, 2026-05-01, no store | n, d | none | placeholder `(00482913, 2026-05-01, ?, ?)` (store unknown, BD26), or it joins the placeholder in the row above if both references exist (3.5) |
| Misc `00482913` | n | A, B, C, D | ambiguous links to all four |
| Misc `11112222` | n | none | placeholder `(11112222, ?, ?, ?)` |

3.4 **Outcome per reference:** exactly one saved match gives a link with `match: "exact"`. Two or more saved matches give one link to **each** match, with `match: "ambiguous"` (BD3). Zero saved matches: the reference resolves against placeholders (3.5).

3.5 **Placeholders for unmatched Transaction references.** This step runs after every reference has been tried against the saved documents, and is deterministic:
1. Collect the zero-match references. Sort them by number of known components, most first, then by known values, then by source document ID.
2. For each reference, find the placeholders already created that match it (3.3, where a placeholder's unknown components never match a component the reference knows).
   - One match: attach to it (`exact`).
   - Two or more: attach to each (`ambiguous`).
   - None: create a new placeholder whose key holds exactly the reference's known components. Its other components are unknown (`null`).
3. Because the most specific references go first, a number-only Misc reference joins an existing `(number, date, store)` placeholder instead of creating a second "Transaction 00482913".

   Example: an activation row `(11112222, 2026-05-01, 042)` and Misc `11112222`, both with zero saved matches, give **one** placeholder `(11112222, 2026-05-01, "042", ?)` with both attached as `exact`.

Gift Card and Online Order placeholders are keyed by the number alone and deduplicated by it.

3.6 **Placeholder ID:** `"ph-" + type + "-" + sha256(text).hexdigest()[:12]`, where `text` is:
- for a Transaction: `f"{investigation_id}:transaction:{number}|{date or '?'}|{store or '?'}|{register or '?'}"`. `?` marks an unknown component. A placeholder's store is `?` when none of its references gave a store (BD26), and its register is always `?`. A placeholder never has a blank `""` component, because references never carry blanks.
- for the other types: `f"{investigation_id}:{type}:{number}"`.

The ID stays the same as long as the placeholder's key doesn't change, and it contains no card number (B13).

3.7 **Placeholder prefill (BD14, BD40, BD41):** the placeholder's known key components are always filled in. Unknown components (store when no reference gave one, register always) are `null`, so the form shows store as a missing required field. A single-value field is filled only when every attached reference that **gives** a value for it gives the same value; references that give none (R5, R6, or an order row with a blank store) are ignored. Other fields:

| Placeholder type | From | Single-value fields | Derived rows (one per qualifying reference, in a stable order: source document ID, then row position) |
|---|---|---|---|
| Transaction | R1 transaction row | `time` ← row `time` | none (the activation is where the card was bought, not a tender) |
| Transaction | R2a transaction row | `time` ← row `time` | one payment row `{type: "gift_card", gift_card_number: <the card>, amount_cents: −(row.amount_cents)}`. If the row amount is blank, `amount_cents` is `null` |
| Transaction | R5 Misc | none | none |
| Online Order | R1 order row | `placed_date` ← row `date`, `placed_time` ← row `time`, `pickup_store_number` ← row `store_number` | none (same reason as R1 above) |
| Online Order | R2a order row | `placed_date` ← row `date`, `placed_time` ← row `time`, `pickup_store_number` ← row `store_number` | one payment row, built exactly like the R2a transaction-row case |
| Online Order | R6 Misc | none | none |
| Gift Card | R2b Transaction payment | none | one history row `{type: "transaction", transaction_number, date, time, store_number}` copied from the paying Transaction, `order_number: null`, `amount_cents: −(payment.amount_cents)`, `activation: false` |
| Gift Card | R3 Online Order payment (BD41) | none | one history row `{type: "online_order", order_number}` from the paying Order, `date` ← `placed_date`, `time` ← `placed_time`, `store_number` ← `pickup_store_number` (`null` if blank), `transaction_number: null`, `amount_cents: −(payment.amount_cents)`, `activation: false` |
| Gift Card | R4 Misc payment | none | none (Misc can't be a history row) |

The `−(...)` is the sign flip from BD25. **No derived row on a Gift Card placeholder is ever marked as the activation**, because no reference tells the backend how the card was activated. A Gift Card placeholder therefore never satisfies BD39 on its own: the form shows the activation error until the user marks or adds a row (UI-39).

**Worked example (BD25).** Transaction `00482913` (03-14-2026, store 042) has a payment row `gift_card 6006491234567890123, amount_cents: -2500`: a $25.00 return loaded onto the card. No Gift Card document exists yet.
- The Gift Card placeholder `…0123` gets the history row `{transaction_number: "00482913", date: "2026-03-14", time: "18:05", store_number: "042", amount_cents: 2500}`, which is **+$25.00 on the card**.
- The opposite direction: a saved Gift Card has a history row for transaction `11112222` (05-01-2026, store 042) with `amount_cents: -4000` (it spent $40.00), and no such Transaction exists. The Transaction placeholder gets the payment row `{type: "gift_card", gift_card_number: "6006491234567890123", amount_cents: 4000}`, which is **+$40.00 paid by that tender**.

3.8 **Promotion:** POSTing a real document makes the references that match it resolve to it on the next read (3.4 runs before 3.5), and the placeholder disappears once nothing is attached to it.
- The user must fill in the store if the placeholder didn't know it (BD26). Any store matches the references that had no store.
- If the user keeps the prefilled key parts and adds a register number, the references still match, because they don't know the register.
- If the user changes a prefilled date or store, the references no longer match and the placeholder stays. That is correct: the documents disagree, and the agent can see it.
- The promoted document's node takes over the placeholder's saved position (BD37). That happens in `document_service`, not here: `resolve` stays pure and knows nothing about positions ([node-positions.md](node-positions.md) 8.6).

3.9 **Edge merging (BD43):** group the links by their **unordered** pair of documents `{a, b}`. Each group becomes one edge:
- `kind`: the highest priority present, `activated` > `used_in` > `related`.
- `source`, `target`: the direction of the winning kind's links (table 3.2). Every link of one kind between one pair has the same direction, so this is well defined.
- `id`: `e-{kind}-{source}-{target}` for the winning kind and direction (graph-output).
- `refs`: the sorted union of the distinct `ref` values of **every** link in the group, whatever its kind or direction.
- `ref_count`: the total number of links in the group.
- `match`: `"exact"` if **any** link in the group is exact, otherwise `"ambiguous"`.
- Status (3.10) and importance (graph-output 4.4) then follow from the merged edge as before.

*(Amended 2026-12-09, BD43. It used to say "links with the same `(source, target, kind)` merge into one edge", so opposite-direction links drew two edges.)*

Example: card X's history is ambiguous between transactions A and B, and A's own payment row uses card X (R2b, always exact). Then the X→A edge is `exact` with `refs: ["gift_card_history","payment"]`, and the X→B edge stays `ambiguous`.

Activation example (BD43): Transaction T pays with card X (R2b, X→T `used_in`), and X's activation row is T (R1, T→X `activated`). The result is **one** edge `e-activated-T-X`, source T, target X, `kind: "activated"`, `refs: ["gift_card_activation","payment"]`, `ref_count: 2`, `match: "exact"`. This is the usual case when an incomplete card X, prefilled from T's payment, has that row marked as the activation and is saved. If X's activation row is instead ambiguous between A and B, and A pays with X, then A–X is one `activated` edge A→X, `exact`, and B→X stays `activated`, `ambiguous`.

Order example (BD40): card X has a non-activation order row for order O, and O has a gift card payment with card X (R3). Both are X→O `used_in`, so they merge into one edge with `refs: ["gift_card_history","payment"]`, `ref_count: 2`. If X's **activation** row is order O instead, the result is **one** edge `e-activated-O-X`, O→X `activated`, `refs: ["gift_card_activation","payment"]`, `ref_count: 2`, `exact` (BD43).

3.10 **Edge status:** `incomplete` if either end is a placeholder or `match == "ambiguous"` (B5, BD15). Otherwise `complete`.

3.11 **`referenced_by`:** on each document, the distinct referencing documents, with `match` `"exact"` if any link from that referencing document to this one is exact, otherwise `"ambiguous"`. It is built from the links, not from the merged edges, so BD43 doesn't change it: in the activation example above, X lists T, and T lists X.

3.12 **Determinism:** nodes are ordered by type (transaction, gift_card, online_order, misc), then by key tuple or name, then by ID. Edges are ordered by ID. The same data always gives identical output.

3.13 Resolution never raises an exception because of data content.

3.14 **Relating amounts (BD25).** All amount relationships go through one helper, `services/money.py: card_view(payment_amount_cents) -> int`, which returns `-payment_amount_cents`. Prefill (3.7) uses it, and so must any future feature that shows an amount on an edge, sums amounts across a card and its transactions, or compares a history amount with a payment amount (for example a check that history `+2500` agrees with payment `-2500`). Code must never compare a card-view amount with a transaction-view amount directly. v1 shows no amounts on edges and runs no amount checks (BD19). If either is added later, edge amounts are shown in **card view** for `activated` and `used_in` edges.

## Acceptance criteria
- [ ] Every row of the matching table in 3.3 produces exactly the stated result.
- [ ] Ambiguous references produce one edge per candidate, with `match: "ambiguous"`, `status: "incomplete"` and classes including `incomplete ambiguous`. No error status.
- [ ] An ambiguous X→A history edge that is also confirmed by A's own payment with card X becomes `match: "exact"` and `complete`.
- [ ] An activation row `(11112222, 2026-05-01, 042)` and a Misc `11112222`, with no saved match, produce exactly one placeholder, prefilled with number, date, store and the activation time. Both are listed in `referenced_by`.
- [ ] POSTing `(11112222, 2026-05-01, 042, 003)` removes that placeholder, and both edges point at the new document as `complete`. POSTing `(11112222, 2026-05-02, 042, "")` instead leaves the placeholder in place (the dates disagree).
- [ ] A history reference with no store and no saved match produces a Transaction placeholder with `store_number: null`, and its title has no store part. POSTing the real Transaction with any store (and the same number and date) promotes it.
- [ ] **Sign convention (BD25):** a Transaction with the gift card payment `-2500` and no Gift Card document produces a Gift Card placeholder whose history has one row for that transaction with `amount_cents: 2500`. A gift card payment of `+4000` gives a history row of `-4000`. A saved Gift Card with a history row of `-4000` for a missing transaction produces a Transaction placeholder with the payment row `{type: "gift_card", gift_card_number: <card>, amount_cents: 4000}`. A history row with a blank amount gives a payment row with `amount_cents: null`. `card_view(-2500) == 2500`, `card_view(4000) == -4000`, `card_view(0) == 0`. No other module negates an amount (checked by code review).
- [ ] **Typed history rows (BD40):** a Gift Card whose activation row is order `88812345` (saved) gives one edge Online Order → Gift Card, kind `activated`, `refs: ["gift_card_activation"]`, `exact`. A non-activation order row gives Gift Card → Online Order `used_in`. An order row never produces an ambiguous link.
- [ ] An activation order row for an unknown order `88812345` (03-20-2026, 09:30) creates one Online Order placeholder with `placed_date: "2026-03-20"`, `placed_time: "09:30"` and no payment rows. A non-activation order row with `amount_cents: -2000` instead gives the payment row `{type: "gift_card", gift_card_number: <card>, amount_cents: 2000}`. Two cards' rows for the same unknown order with different dates give one placeholder with `placed_date: null`. Order rows with store `017` and a blank store give `pickup_store_number: "017"`; stores `017` and `042` give `null`. An order row with store `099` still links to saved order `88812345` whatever its pickup store.
- [ ] **BD41:** a saved Online Order with the gift card payment `+3000` and no Gift Card document produces a Gift Card placeholder with one history row `{type: "online_order", order_number, date: <placed_date>, time: <placed_time>, transaction_number: null, store_number: <pickup_store_number or null>, amount_cents: -3000, activation: false}`.
- [ ] No derived history row on a Gift Card placeholder has `activation: true`.
- [ ] **One edge per pair (BD43):** T pays with card X, and X's activation row is T: exactly one edge between T and X, `e-activated-T-X`, `refs: ["gift_card_activation","payment"]`, `ref_count: 2`, `match: "exact"`, `complete`. The same with order O gives exactly one edge `e-activated-O-X`. No two edges ever join the same two nodes. `referenced_by` still lists T on X and X on T.
- [ ] Deleting a matched Transaction brings back the placeholder or the ambiguous links. Deleting the only referencer removes the placeholder.
- [ ] Placeholder IDs stay the same between calls and contain no card numbers.

## Course requirements
See [../project/requirements.md](../project/requirements.md).
Traces: FR-04, FR-05, FR-08, FR-10 (full map in [../project/traceability.md](../project/traceability.md)). Importance (BD27) needs nothing from resolution; it is applied in graph output (4.3, 4.4). Still open:
- F13: transaction-to-transaction links, possibly a future R7.
- F10: a performance target, because B11 says investigations are small.

## Resolved follow-ups
- **F2. Reverse-direction prefill — confirmed by the user (2026-11-17).** Along with the flip from a transaction's gift card payment into a placeholder card's history, 3.7 also does the reverse: a gift card history entry prefills a gift card payment row on a placeholder Transaction, with the sign flipped. The 3.7 table row and the matching acceptance criterion above stay as written.
