# Backend: Data Model

- **Status:** Agreed (from `backend-graphing-design.md` v3). Updated 2026-11-17 (user decisions): the `important` field (BD27) and the investigation settings schema (BD29). Updated 2026-12-09 (user decisions, found in testing): typed Gift Card history rows (BD38, supersedes BD17) and the activation as a marked history row (BD39); the `activation` block and `ActivationAmountCents` are removed. Second update 2026-12-09: Online Order history rows may have a store (BD38 amended).
- **Scope:** The authoritative field types and validation rules for every document type (Transaction, Gift Card, Online Order, Misc), the repeatable Payment and Gift Card history rows, natural keys and the Transaction key tuple, document titles, and how the Pydantic `*In` / `*Out` schemas are split. Also records how this design resolved inconsistencies in the planning notes. The Investigation entity is in [api.md](api.md).
- **Master plan:** [../master-plan.md](../master-plan.md) (cross-cutting B6, B7, B8, B15, BD25 live there)
- **Related:** [persistence.md](persistence.md) (tables for these fields), [relationship-resolution.md](relationship-resolution.md) (how keys are matched), [api.md](api.md) (endpoints using these schemas), [../ui/documents-page.md](../ui/documents-page.md) (the form view of these fields)

## Decisions
| # | Decision | Rationale | Alternatives considered |
|---|---|---|---|
| B14 | **Natural keys, unique within an investigation:** **Transaction = (transaction_number, date, store_number, register_number)**. Online Order = `order_number`. Gift Card = `gift_card_number`. Misc has no key. A duplicate on create or update returns `409` with `existing_id` | User decision: a transaction number repeats across stores, registers and days. Order and card numbers are unique across the retailer by their nature, so they keep single-number keys | The number alone (rejected by the user) |
| BD1 | **In a saved Transaction's identity, a blank register number counts as the empty value `""`, which matches exactly.** `(00482913, 2026-03-14, "042", "")` and `(00482913, 2026-03-14, "042", "003")` are different transactions. Store number can never be blank (BD26) | The user asked for exact matching of missing values. It keeps uniqueness well defined while register stays optional | Make register required; treat a blank register as a wildcard in uniqueness (then two documents could each "cover" the other) |
| BD5 | Gift card numbers allow 1 to 24 digits | Accepted default (OQ-2) | A fixed length |
| BD16 | An amount is required on every payment row. Misc node names don't need to be unique | Accepted assumptions A1 and A6 | — |
| BD17 | **Superseded by BD38 and BD39 (2026-12-09).** Was: "Online orders can't appear in gift card history. History entries reference transactions only" | Accepted default (OQ-14). Reversed because testing showed cards spent on, or bought through, online orders could not be recorded | — |
| BD38 | **Gift Card history rows are typed** (supersedes BD17). Each row has a `type`, `"transaction"` or `"online_order"`, used the same way as a payment row's `type`. A **Transaction row** has `transaction_number` (required), `date` and `time` (required), `store_number` (optional) and `amount_cents` (optional). An **Online Order row** has `order_number` (required), `date` and `time` (required, the order's placed date and time), `store_number` (optional, for example the pickup store) and `amount_cents` (optional). The number field that belongs to the other type must be `null`, or the API returns 422. *(Amended 2026-12-09, user decision: order rows may have a store; first written as "It has no store".)* Every row has `activation` (BD39). Amounts are in card view (BD25) | Found in testing: a card spent on an online order could not be recorded in its history (user decision 2026-12-09) | Keep BD17; a second, order-only history list |
| BD39 | **The activation is a marked history row.** The separate `activation` block is removed. A saved Gift Card needs **at least one** history row, and **exactly one** row with `activation: true`. That row may be either type, so an Online Order can be a card's activation. Its `amount_cents` may be blank but can't be negative (the BD25 activation rule, moved to the marked row). Other rows' amounts stay signed | Found in testing: an Online Order couldn't be the activation, and there was no easy way to say which history item was the activation (user decision 2026-12-09) | Keep the activation block and add an order option to it; make activation optional |
| BD24 | The backend Transaction `title` includes the other identity parts: `Transaction 00482913 · 03-14-2026 · Store 042 · Reg 003`. A blank register is left out. On a placeholder, unknown parts are left out | Two transactions can now share a number, so `Transaction <number>` alone would give duplicate list titles. User confirmed (v3). The matching page-and-ui-layout change is follow-up F1 | Keep the number-only title |
| BD26 | **Store number is required on Transaction documents.** Register number stays optional. References (Gift Card history rows, including the activation row, and Misc) may still leave store blank, meaning "unknown" (BD2). A Transaction placeholder created from a reference with no store keeps store unknown (`null`) until the real document is saved | User decision (v3). Removes the case where a reference that gives a store could never match a saved transaction with a blank store | Optional store with blank counting as `""` (v2) |
| BD29 | **Investigation settings schema** (UI choices in D27). Colors are stored and sent as **palette token names**, never hex. `InvestigationSettingsIn` is a **full replacement**: all four type styles and the edge color are required. **Validation:** two document types with the same `(color, shape)` return 422 with code `indistinct_styles` and the list of clashing types. The defaults are D9's styles, with `important_edge_color: "ink"` | Token names keep hex out of everything except `palette.ts` and `global.css` (color-system). Full replacement makes the distinctness check simple | Hex values; partial PATCH of single types |

## General rules
"digits(1..N)" means a string matching `^[0-9]{1,N}$`. Strings are trimmed of surrounding whitespace before validation. An empty string on an optional field is stored and returned as `null`.

## Shared value types
| Name | Python (Pydantic) | TypeScript | Rule | Example |
|---|---|---|---|---|
| `TxnNumber` | `Annotated[str, StringConstraints(pattern=r"^[0-9]{1,8}$")]` | `string` | digits(1..8) | `"00482913"` |
| `OrderNumber` | same | `string` | digits(1..8) | `"77120045"` |
| `GiftCardNumber` | pattern `^[0-9]{1,24}$` | `string` | digits(1..24) | `"6006491234567890123"` |
| `StoreNumber` | pattern `^[0-9]{1,3}$` | `string` | digits(1..3) | `"042"` |
| `RegisterNumber` | pattern `^[0-9]{1,3}$` | `string` | digits(1..3) | `"003"` |
| `IsoDate` | `datetime.date` | `string` (`YYYY-MM-DD`) | must be a real calendar date | `"2026-03-14"` |
| `Time24` | pattern `^([01][0-9]\|2[0-3]):[0-5][0-9]$` | `string` | `00:00` to `23:59` | `"18:05"` |
| `AmountCents` | `Annotated[int, Field(ge=-9_999_999, le=9_999_999, strict=True)]` | `number` (integer) | -$99,999.99 to $99,999.99. `0` is allowed. Floats and strings are rejected. Used for payment and history amounts. The sign follows BD25. The activation row's extra "not negative" rule is a row check (BD39), not a separate type | `-2550` (a $25.50 return, in transaction view) |
| `HistoryRowType` | `Literal["transaction","online_order"]` | union | BD38 | `"online_order"` |
| `StateCode` | pattern `^[A-Z]{2}$`, uppercased before validation | `string` | | `"WI"` |
| `ShortText` | `str`, 1 to 200 characters | `string` | | `"Suspicious return"` |
| `Notes` | `str \| None`, at most 10,000 characters | `string \| null` | | |
| `PaymentType` | `Literal["credit_card","gift_card","cash","other"]` | union | | |
| `DocumentType` | `Literal["transaction","gift_card","online_order","misc"]` | union | | |
| `DocumentStatus` | `Literal["complete","incomplete"]` | union | `incomplete` only for placeholders | |
| `DocumentId` | `str` | `string` | A saved document is its integer ID as a string. A placeholder is `"ph-<type>-<12 hex>"` ([relationship-resolution](relationship-resolution.md) 3.6) | `"12"` |

## Payment (repeatable row)
| Field | Type | Required | Rule |
|---|---|---|---|
| `type` | `PaymentType` | yes | |
| `gift_card_number` | `GiftCardNumber \| None` | only when `type == "gift_card"` | Must be `null` for every other type, or the API returns 422 |
| `amount_cents` | `AmountCents` | yes | **Transaction view** (BD25): positive = paid with this tender, negative = returned to this tender. A $25.00 return loaded onto a gift card is `{"type":"gift_card", ..., "amount_cents": -2500}` |

Rows keep the order the user entered them in (`position`).

## Transaction
| Field | Type | Required | Part of the key? | Example |
|---|---|---|---|---|
| `transaction_number` | `TxnNumber` | yes | yes | `"00482913"` |
| `date` | `IsoDate` | yes | yes | `"2026-03-14"` |
| `time` | `Time24` | yes | no | `"18:05"` |
| `store_number` | `StoreNumber` | **yes** (BD26) | yes | `"042"` |
| `register_number` | `RegisterNumber \| None` | no | yes (blank counts as `""`, BD1) | `"003"` |
| `payments` | `list[Payment]`, at least 1 | yes | no | |
| `notes` | `Notes` | no | no | |

**Transaction key tuple** (used for uniqueness and for matching): `(transaction_number, date.isoformat(), store_number, register_number or "")`.

## Gift Card
| Field | Type | Required |
|---|---|---|
| `gift_card_number` | `GiftCardNumber` | yes, key |
| `history` | `list[GiftCardHistoryEntry]`, **at least 1**, exactly one with `activation: true` (BD39) | yes |
| `notes` | `Notes` | no |

There is no `activation` field (removed by BD39). The card's activation is the history row marked `activation: true`.

**GiftCardHistoryEntry** (repeatable row, BD38). One flat model with a `type` discriminator, like Payment:

| Field | Python | TypeScript | Required | Rule |
|---|---|---|---|---|
| `type` | `HistoryRowType` | `"transaction" \| "online_order"` | yes | |
| `transaction_number` | `TxnNumber \| None` | `string \| null` | only when `type == "transaction"` | Must be `null` on an `online_order` row |
| `order_number` | `OrderNumber \| None` | `string \| null` | only when `type == "online_order"` | Must be `null` on a `transaction` row |
| `date` | `IsoDate` | `string` | yes | For an order row, the order's placed date |
| `time` | `Time24` | `string` | yes | For an order row, the order's placed time |
| `store_number` | `StoreNumber \| None` | `string \| null` | no | Allowed on both row types. Never used to match an order row (BD40) |
| `amount_cents` | `AmountCents \| None` | `number \| null` | no | **Card view** (BD25): positive = value put onto the card (activation, reload, return credited to the card), negative = value spent from the card. On the activation row it can't be negative (BD39) |
| `activation` | `bool = False` | `boolean` | no (defaults to `false`) | BD39 |

Rows keep their order (`position`). The activation row may be at any position.

**Validation (all 422 with the standard body, BD8). Messages never contain a card, transaction or order number:**

| Check | Where | Message |
|---|---|---|
| `type == "transaction"` with `transaction_number` missing | row `model_validator` | "A transaction history row needs a transaction number" |
| `type == "transaction"` with `order_number` set | row | "Only online order history rows can have an order number" |
| `type == "online_order"` with `order_number` missing | row | "An online order history row needs an order number" |
| `type == "online_order"` with `transaction_number` set | row | "Only transaction history rows can have a transaction number" |
| `activation: true` and `amount_cents < 0` | row | "The activation row's amount can't be negative" |
| `history` empty | `GiftCardIn` (`Field(min_length=1)`) | Pydantic's standard "at least 1 item" message |
| Zero, or two or more, rows with `activation: true` | `GiftCardIn` `model_validator` | "Mark exactly one history row as the activation" |

Example row pair: `{"type":"transaction","transaction_number":"00482913","order_number":null,"date":"2026-03-14","time":"14:05","store_number":"042","amount_cents":5000,"activation":true}` and `{"type":"online_order","transaction_number":null,"order_number":"88812345","date":"2026-03-20","time":"09:30","store_number":"017","amount_cents":-2000,"activation":false}`.

## Online Order
| Field | Type | Required |
|---|---|---|
| `order_number` | `OrderNumber` | yes, key |
| `placed_date` | `IsoDate` | yes |
| `placed_time` | `Time24` | yes |
| `customer_city` | `ShortText \| None` | no |
| `customer_state` | `StateCode \| None` | no |
| `pickup_store_number` | `StoreNumber \| None` | no |
| `payments` | `list[Payment]`, at least 1 | yes |
| `notes` | `Notes` | no |

## Misc
| Field | Type | Required |
|---|---|---|
| `name` | `ShortText` | yes (not unique) |
| `date` | `IsoDate` | yes |
| `time` | `Time24` | yes |
| `transaction_number` | `TxnNumber \| None` | no (a number-only reference, see R5) |
| `order_number` | `OrderNumber \| None` | no (a reference) |
| `payments` | `list[Payment]`, 0 or more | no |
| `notes` | `Notes` | no |

## Pydantic schema split (`schemas/`)
- Every `*In` model has `important: bool = False` (BD27). PUT replaces the whole document, so the client always sends the current value. Every `*Out` model has `important: bool`, which is always `false` for placeholders.
- `*In` models are **strict**: every required field is required. Used for POST and PUT bodies. `DocumentIn = Annotated[TransactionIn | GiftCardIn | OnlineOrderIn | MiscIn, Field(discriminator="type")]`.
- `GiftCardActivationIn` and `GiftCardActivationOut` are removed (BD39). `GiftCardHistoryEntryOut` always includes every key of the table above; keys that don't apply to the row's `type` are `null`.
- `*Out` models have the same fields, all optional, plus `id`, `investigation_id`, `type`, `status`, `title`, `referenced_by: list[DocumentRef]`, `created_at`, `updated_at` (`null` for placeholders).
- `DocumentRef = {id: DocumentId, type: DocumentType, title: str, match: "exact" | "ambiguous"}`. `match` tells the delete warning and the PropertyPanel whether the referencing document points at this one alone or at it and others.
- `title`:
  - Transaction: per BD24.
  - Gift Card: `Gift Card …<last 4>`.
  - Online Order: `Online Order <number>`.
  - Misc: `<name>`.

## Investigation settings (BD29)
| Name | Python (Pydantic) | TypeScript | Example |
|---|---|---|---|
| `NodeColorToken` | `Literal["ink","slate","mist","rose","crimson"]` | union | `"crimson"` |
| `EdgeColorToken` | `Literal["ink","slate","crimson"]` | union | `"ink"` |
| `NodeShape` | `Literal["ellipse","rectangle","round-rectangle","triangle","diamond","hexagon","octagon","star"]` | union | `"hexagon"` |
| `TypeStyle` | `{color: NodeColorToken, shape: NodeShape}` | interface | `{"color":"slate","shape":"ellipse"}` |
| `InvestigationSettingsIn` | `{node_styles: {transaction, gift_card, online_order, misc: TypeStyle}, important_edge_color: EdgeColorToken}`, every key required | interface | |
| `InvestigationSettingsOut` | `InvestigationSettingsIn` fields plus `is_default: bool` (true when the effective values equal the defaults) | interface | |

**Defaults:** transaction `slate`/`ellipse`, gift_card `crimson`/`round-rectangle`, online_order `ink`/`hexagon`, misc `rose`/`diamond`, important_edge_color `ink`.

## Validation behavior
- 2.9 Negative and zero amounts are accepted on payment and history rows. Payment totals may be negative. A negative amount on the activation history row returns 422 (BD25, BD39). The backend stores each amount exactly as entered, in its own document's point of view, and never flips a sign on write. Flipping happens only when the backend relates two documents ([relationship-resolution](relationship-resolution.md) 3.7, 3.14).
- 2.10 A Transaction without a store number returns 422 (BD26).

(Behaviors 2.1 to 2.8 are in [api.md](api.md).)

## Plan inconsistencies and how this design resolves them
| Source line in `initial-plans.md` | Problem | Resolution |
|---|---|---|
| L36 `activation date*: DD-YYYY`, L45 `date*: DD-YYYY` | Contradicts `MM-DD-YYYY` on L23, L52 and L63 | A typo for `MM-DD-YYYY` (D18). Stored as ISO (B8) |
| L22, L32, L35, L44, L52, L65, L66: number fields typed `INT` | Overflow, and lost leading zeros | Digits-only strings (B6) |
| L32 24 X's for a gift card number | Real cards are often 16 or 19 digits | 1 to 24 digits (BD5) |
| L24, L37, L46, L53 `time*: 2400` | `24:00` is not a valid time | `HH:MM`, `00:00` to `23:59`, in the API. Forms take military time `HHMM`, `0000` to `2359` (D17) |
| L28, L39, L48: `$XXX.XX REAL` vs `$XXXX.XX REAL` | Two different caps, and float money | Integer cents with a $99,999.99 magnitude cap. Payments and history are signed, activation is 0 or more, and the sign convention is BD25 (B7) |
| L54 / L55 state `TEXT`, city `XX TEXT` | The `XX` belongs to state | State is 2 uppercase letters, city is free text |
| L57, L67 "added to a single transaction" | Copied text | Payments belong to any document type that has them |
| L57 `payment type*` vs L67 Misc `payments:` | Is a payment required? | At least 1 for Transaction and Online Order, 0 or more for Misc |
| L72 "and vice versa" | A Transaction has no field that records which card it activated | Completeness depends on node existence (B5, BD18). Two-way confirmation is recorded in `refs` |
| L80 "a new sheet for each node type" | CSV has no sheets | A sectioned single CSV (BD9) |
| L22 "Transaction number" treated as the identifier (implied by L72) | The number repeats across stores, registers and days (user answer) | Composite key (B14), partial-reference matching ([relationship-resolution](relationship-resolution.md) section 3) |

## Acceptance criteria
- [ ] A Transaction with a 24-digit gift card payment and a leading-zero transaction number stores and returns both strings unchanged.
- [ ] Payment and history `amount_cents` accept `-9999999`, `0` and `9999999`. They reject `-10000000`, `10000000`, `25.5` and `"2550"` with 422.
- [ ] On the activation row, `amount_cents` accepts `null`, `0` and `9999999` and rejects `-1` with 422. On any other history row, `-1` is accepted.
- [ ] A Gift Card with no history rows, with no row marked `activation`, or with two marked rows returns 422. A Gift Card whose only row is an `online_order` row marked `activation` is accepted.
- [ ] A `transaction` history row without `transaction_number`, or with an `order_number`, returns 422. An `online_order` row without `order_number`, or with a `transaction_number`, returns 422. An `online_order` row with or without a `store_number` is accepted. A body with an `activation` object returns 422 (unknown field).
- [ ] Saving and reading back a Gift Card returns its history rows in order, with `type`, `activation` and every amount unchanged.
- [ ] A Transaction with a missing or empty `store_number` returns 422. A Transaction with no `register_number` is accepted.
- [ ] A `cash` payment with a `gift_card_number` returns 422. A `gift_card` payment without one returns 422.
- [ ] Transaction and Online Order with 0 payments return 422. Misc with 0 payments is accepted.
- [ ] `2026-02-30` and `24:00` return 422.
- [ ] Saving and then reading back any document returns every amount with the sign it was saved with.

- [ ] A document saved without `important` reads back `important: false`. A placeholder always has `important: false`.
- [ ] `InvestigationSettingsIn` rejects a hex value, an unknown shape, `"rose"` as the important-edge color, and two types with the same color and shape (422 `indistinct_styles`).

## Course requirements
Traces: FR-03 to FR-06, FR-12, FR-13, FR-14, UC02, UC08 (full map in [../project/traceability.md](../project/traceability.md)). Still open:
- F12: FR-06 "description" maps to Notes.
- F14: interview Q3 asks for personal-information fields.
