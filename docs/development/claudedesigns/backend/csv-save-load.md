# Backend: CSV Save and Load

- **Status:** Agreed (from `backend-graphing-design.md` v3, behavior section 5 and the `ImportReport` interface). Updated 2026-11-17 (user decisions): BD33 (`important` column and optional `settings` section). Updated 2026-11-23 (user decision, Starting An Investigation diagram): BD34, a file without the validity marker is rejected with 422; best-effort parsing of markerless files is dropped. Updated 2026-11-24 (user-approved implementation plan): the full column layout, 5.10, including row 2 and the `unknown_section` warning. Updated 2026-12-09 (user decisions, found in testing): format version 2 for typed Gift Card history rows and the activation row (BD42); version 1 files are upgraded on load (5.11); new problem code `invalid_activation`. Second update 2026-12-09: `store_number` allowed on `online_order` history rows.
- **Scope:** `services/csv_service.py`, `GET .../export.csv` and `POST /investigations/import`: the single sectioned CSV file, the validity marker, the name row, the full column layout of every section, `ref` / `parent_ref` row joins, cell writing rules (including formula escaping and money), import parsing, the two-step dry-run import, skipped-row rules, the `ImportReport`, and which conditions return an error status.
- **Master plan:** [../master-plan.md](../master-plan.md) (B6 digit strings, B7 cents, B8 date formats, BD25 signs)
- **Related:** [data-model.md](data-model.md) (rows are validated against `*In` models), [relationship-resolution.md](relationship-resolution.md) (references re-resolve on load), [api.md](api.md) (endpoint rows, B16 `last_exported_at`), [../ui/app-shell.md](../ui/app-shell.md) (Save, Load, LoadReportDialog)

## Non-goals
- Node positions (user decision 2026-11-24, BD35). Export writes none and import creates none, so a loaded investigation gets a fresh automatic layout. A future optional `layout` section keyed by `ref` is follow-up F22.

## Decisions
| # | Decision | Rationale | Alternatives considered |
|---|---|---|---|
| B17 | CSV import is **stateless and two-step**: `?dry_run=true` returns the report. To proceed, the same file is posted again with `dry_run=false` | Matches LoadReportDialog without server-side import sessions | Server-side import session |
| BD9 | The CSV is **one `.csv` file split into sections** (OQ-9 option a). Sections are joined by export-local row references (BD10). Dates are written `MM-DD-YYYY` | Accepted default (OQ-9). It is still one CSV and opens in Excel | A zip of CSVs; XLSX |
| BD10 | Each document row in the CSV has a `ref` column (`T1`, `G1`, `O1`, `M1`, assigned at export time). The payment and history sections point at their parent through `parent_ref`, never through natural key columns | With a 4-part transaction key, repeating the key on every child row is clumsy and error-prone. Misc has no key at all | Repeat the natural key columns on child rows |
| BD11 | CSV amount cells are written as plain signed decimals (`-25.50`, `1250.00`) under a header ending in `($)`, are **never** formula-escaped, and are parsed with `Decimal`, never `float` | Keeps amounts as real numbers in a spreadsheet. A leading `-` on a number is not a formula risk | `$`-prefixed text cells; escaping every leading `-` |
| BD12 | The validity marker is the first row `TXNWEAVE_SAVE,format_version,1`. *(Version value amended by BD42: export writes `2`; import accepts `1` or `2`.)* | Accepted assumption A2 | — |
| BD13 | Import always creates a **new** investigation. The file limit is 5 MB | Accepted assumptions A3 and A4 | Merge into the open investigation |
| BD34 | **A file without the validity marker is rejected.** If row 1 is not the BD12 marker (matching rule in 5.2), `POST /investigations/import` returns **422** with the app error body `{"detail": {"code": "not_a_txnweave_file", "message": "This file is not a TxnWeave save file."}}`, for both `dry_run=true` and `dry_run=false`. Nothing is parsed or written. There is no "load anyway" for such files. Files that **do** have the marker still never get an error status for their content: their problems go in the `ImportReport` (5.8) | User decision (2026-11-23), following the "format == expected format" branch of the Starting An Investigation diagram, where a wrong format is an error with no way to proceed (former Q3). Replaces the old best-effort parse of markerless files | Problem entry with "load anyway" (old 5.2); a hybrid that accepts markerless files with known section headers |
| BD33 | **Importance and settings in the CSV.** (a) Each document section (`transactions`, `gift_cards`, `online_orders`, `misc`) has an `important` column, written as `true` or `false`. (b) The export always writes an optional **`settings`** section **last**, with the columns `setting,color,shape` and five rows: `transaction`, `gift_card`, `online_order` and `misc` (color token and shape), and `important_edge` (color token, blank shape). Values are the effective ones (BD29). **On import, settings never affect whether documents import.** A missing section means the defaults, with no problem reported. The rules are in 5.9. `format_version` stays `1`, because no file has been released yet *(superseded by BD42, which bumps it to `2` for a different change)* | User decision (former F4): settings are saved with the export, and documents must still import without them | A separate settings file; bumping `format_version` |
| BD42 | **CSV format version 2** (for BD38, BD39). Export writes the marker `TXNWEAVE_SAVE,format_version,2`. The `gift_cards` section has no activation columns. The `gift_card_history` section has the columns `parent_ref, type, transaction_number, order_number, date, time, store_number, amount ($), activation` (5.10). Import accepts version `1` and `2`. **A version 1 file still loads:** each card's activation columns become history row 0, marked as the activation and placed before that card's old history rows (5.11) | Files saved during testing use version 1 and must keep loading. The version number tells the importer which layout it is reading (user decision 2026-12-09) | Change the columns without a version bump; reject version 1 files |

## 5. Behavior
5.1 **Export:** `GET .../export.csv` streams UTF-8 with a BOM.
- `Content-Disposition: attachment; filename="<sanitized-name>.csv"` (default `untitled-investigation.csv`).
- Sets `last_exported_at`.
- Choosing where to save the file is done in the browser.

5.2 **Validity marker (BD12):**
- Export writes row 1 as exactly `TXNWEAVE_SAVE,format_version,2` (BD42). Row 2 holds the investigation name and export time (5.10).
- **Matching rule:** after removing a UTF-8 BOM, the first three cells of row 1 must be exactly `TXNWEAVE_SAVE`, `format_version`, and `1` or `2`. The version decides the layout: `2` is 5.10, `1` is upgraded per 5.11. Any other version value (for example `3`) fails the rule. Any further cells in row 1 must be blank (a spreadsheet re-save may pad the row with trailing commas). An empty file also fails.
- A file that fails the rule is rejected with 422 `not_a_txnweave_file` (BD34). It never reaches the `ImportReport`.

5.3 **Sections (BD9, BD10):**
- Document sections: `transactions`, `gift_cards`, `online_orders`, `misc`. Child sections: `payments`, `gift_card_history`.
- Every document row starts with a `ref` column (`T1`, `G1`, ...). Child rows carry `parent_ref`.
- The `transactions` section holds all four key columns: `transaction_number`, `date`, `store_number`, `register_number`. A blank `register_number` cell means a blank register (BD1). A blank `store_number` cell is a row problem (5.7), because store is required (BD26).
- Amounts are written exactly as stored, each in its own document's point of view (BD25). Export never flips a sign: payment amounts are in transaction view, and history amounts (including the activation row's) are in card view.
- References (Gift Card history rows, Misc) are written as their own field columns, not as `ref` links. They are re-resolved by [relationship resolution](relationship-resolution.md) (section 3) on load.
- The exact sections, columns and order are in 5.10.

5.4 **Placeholders are not exported.** They are recreated on load.

5.5 **Cell writing rules:**

| Cell kind | Written as | Formula-escaped? |
|---|---|---|
| Free text (name, notes, city, investigation name) | as-is | Yes. A leading `=`, `+`, `-`, `@`, tab or carriage return gets a `'` prefix |
| Digit strings (transaction, order, card, store and register numbers) | as-is | No. These cells can only contain digits, so there is no risk |
| Dates / times | `MM-DD-YYYY` / `HH:MM` | No |
| Amounts | Plain signed decimal with exactly 2 decimals, no `$` and no thousands separator: `-25.50`, `0.00`, `1250.00`. The header names the unit, for example `amount ($)` | **No** (BD11). A leading `-` on a number is not a formula, and escaping it would turn the amount into text |
| Enum values (payment type, history row `type`, `important`, `activation`, setting name, color token, shape) | snake_case value, `true`/`false` | No |

5.6 **Import parsing:**
- Every cell is read as text. One leading `'` is stripped from any cell before parsing.
- **Amounts:**
  - Accepted forms: optional sign and optional `$` in either order (`-25.50`, `-$25.50`, `$-25.50`, `25.5`, `25`). Standard thousands grouping (`1,250.00`) is accepted, and so is Excel's accounting negative `(25.50)`.
  - Parsing uses `Decimal`, never `float`.
  - Rejected: more than 2 decimal places, any other characters, and values outside ±99,999.99. A negative amount on a history row whose `activation` cell is true (or, in a version 1 file, a negative `activation_amount ($)`) is reported as `out_of_range` (BD25, BD39).
  - Import never flips a sign. Values are taken as written.
- **Digit-string cells:** must match their pattern exactly. Scientific notation (`6.00649E+18`) or lost leading zeros caused by Excel are reported as `invalid_format` and never repaired. A message may show at most the last 4 digits of a card number.

5.7 **Import endpoint:** `POST /investigations/import?dry_run=true|false`, with a multipart `file` of at most 5 MB (413 if larger). The marker is checked first (5.2, BD34).
- Rows are validated against the `*In` models.
- `dry_run=true` writes nothing and returns the report.
- `dry_run=false` creates a new investigation in one database transaction and imports the valid rows.
- Skipped rows:
  - Invalid rows. Example: a transaction row with a blank `store_number` produces a problem `{severity: "error", section: "transactions", row: N, field: "store_number", code: "missing_required"}`. The row is skipped, its payment rows are reported as `parent_skipped`, and the import carries on.
  - Child rows whose `parent_ref` is unknown or whose parent row was skipped.
  - Duplicate keys within the file, using the composite tuple for transactions. The first row is kept.
- A Transaction or Online Order whose payment rows were all skipped fails the "at least 1 payment" rule and is skipped too, with a problem entry for it.
- **Gift Cards (BD39):** history rows are validated first, then each card is checked against its rows that were not skipped. A card with no such rows, with none marked `activation`, or with two or more marked, is skipped with one `error` problem: `section: "gift_cards"`, the card's row, `field: "activation"`, code `invalid_activation`, and the message "Gift card …0123 has no history rows", "… has no history row marked as the activation" or "… has 2 history rows marked as the activation" (last 4 digits only). Its remaining history rows get `parent_skipped`.
- **`activation` cell:** read like `important` (5.9): blank or a missing column means `false`; `true`, `false`, `yes`, `no`, `1`, `0` in any case; anything else is a `warning` `invalid_format` and the row is read with `false`. **`type` cell:** must be `transaction` or `online_order`, otherwise the row is skipped with `invalid_format`. A row with the number cell of the other type (an `order_number` on a `transaction` row, or a `transaction_number` on an `online_order` row) is skipped with `invalid_format`. `store_number` is allowed, and optional, on both row types.

5.8 In a file that has the marker, content never causes an error status (G2). The only error statuses are: 422 for a missing file part, for bytes that aren't valid UTF-8, or for a missing marker (`not_a_txnweave_file`, BD34); and 413 for an oversized file.

5.9 **Importing `important` and `settings` (BD33):**
- **`important` cell:**
  - A missing column or a blank cell means `false`.
  - Accepted values, in any case: `true`, `false`, `yes`, `no`, `1`, `0`.
  - Anything else is a `warning` with code `invalid_format`. The row is still imported, with `false`.
- **`settings` section:**
  - A row with an unknown setting name, an invalid token or shape, or a non-blank shape on `important_edge` is a `warning` with code `invalid_setting`. That entry uses its default.
  - If the resulting node styles break the distinctness rule (BD29), there is one `warning` with code `indistinct_styles`, and all four node styles revert to the defaults.
  - A duplicate setting row: the first one is kept, and the duplicate gets an `invalid_setting` warning.
  - If every setting equals the default, no `investigation_settings` row is created (BD30).

5.10 **Column layout** (user-approved implementation plan, 2026-11-24):
- **Row 1** is the marker (BD12, 5.2).
- **Row 2** is `investigation_name,<name>,exported_at,<ISO 8601 UTC>`, for example `investigation_name,Store 042 card ring,exported_at,2026-11-24T15:30:00Z`.
  - Export: a `null` name is written as a blank cell. A blank name means "Untitled investigation". The name is free text, so 5.5 escaping applies.
  - Import: row 2 gives the new investigation's name (blank means `null`). Only the name is used. If row 2 is missing or malformed (its first cell is not `investigation_name`), the investigation gets no name, and **no problem is reported**.
- **Sections:** each section is a blank row, then a row `section,<name>`, then a header row, then the data rows. Export writes the sections in this order:

| # | Section | Header row (exact column order on export) |
|---|---|---|
| 1 | `transactions` | `ref,transaction_number,date,time,store_number,register_number,important,notes` |
| 2 | `gift_cards` | `ref,gift_card_number,important,notes` (BD42) |
| 3 | `online_orders` | `ref,order_number,placed_date,placed_time,customer_city,customer_state,pickup_store_number,important,notes` |
| 4 | `misc` | `ref,name,date,time,transaction_number,order_number,important,notes` |
| 5 | `payments` | `parent_ref,type,gift_card_number,amount ($)`. `parent_ref` is a `T`, `O` or `M` ref |
| 6 | `gift_card_history` | `parent_ref,type,transaction_number,order_number,date,time,store_number,amount ($),activation` (BD42). `parent_ref` is a `G` ref. Cells that don't apply to the row's `type` are blank |
| 7 | `settings` | `setting,color,shape` (BD33, always last) |

- **Column to field mapping:** every column name equals the [data-model](data-model.md) field name, except that a column ending ` ($)` maps to the matching `*_cents` field (`amount ($)` → `amount_cents`), written and parsed per BD11, 5.5 and 5.6. Optional fields that are `null` are written as blank cells, and blank cells are read as `null`.
- **Refs (BD10):** assigned at export, numbered from 1 within each type in the 3.12 order: `T1, T2, …`, `G1, …`, `O1, …`, `M1, …`. Payment rows are written in their parent's order (all `T` parents, then `O`, then `M`), then in the parent's row order (`position`). History rows are written in `G` order, then `position`.
- **Import parsing:**
  - Header cells are matched **by name, not by position**. Columns may appear in any order. Unknown extra columns are ignored.
  - If a required column is missing from a section's header row, every data row of that section gets a `missing_required` problem for that field (and is skipped, per 5.7). A missing optional column means blank for every row (and `false` for `important`, 5.9).
  - An unknown section name gives one `warning` with code `unknown_section` (`section` is the unknown name), and its rows are skipped.
  - Data rows before the first `section` row are ignored (rows 1 and 2 are the marker and name rows). A fully blank row is a separator, never a data row.

Example (the `online_orders` and `misc` sections are left out here for brevity):
```csv
TXNWEAVE_SAVE,format_version,2
investigation_name,Store 042 card ring,exported_at,2026-11-24T15:30:00Z

section,transactions
ref,transaction_number,date,time,store_number,register_number,important,notes
T1,00482913,03-14-2026,18:05,042,003,true,

section,gift_cards
ref,gift_card_number,important,notes
G1,6006491234567890123,false,Bought with cash

section,payments
parent_ref,type,gift_card_number,amount ($)
T1,gift_card,6006491234567890123,25.00
T1,cash,,5.50

section,gift_card_history
parent_ref,type,transaction_number,order_number,date,time,store_number,amount ($),activation
G1,transaction,00470001,,03-01-2026,10:12,042,100.00,true
G1,transaction,00482913,,03-14-2026,18:05,042,-25.00,false
G1,online_order,,88812345,03-20-2026,09:30,017,-20.00,false

section,settings
setting,color,shape
transaction,slate,ellipse
gift_card,crimson,round-rectangle
online_order,ink,hexagon
misc,rose,diamond
important_edge,ink,
```

5.11 **Loading a version 1 file (BD42).** When the marker's version is `1`:
- The `gift_cards` section is read with its v1 columns `activation_transaction_number`, `activation_date`, `activation_time` (required), `activation_store_number` and `activation_amount ($)` (optional). They become **history row 0** of that card: `{type: "transaction", transaction_number, date, time, store_number, amount_cents, activation: true}`.
- A problem in those cells is reported on the `gift_cards` row with the v1 column name as `field` (for example `missing_required` on `activation_date`, or `out_of_range` on a negative `activation_amount ($)`). The card is then skipped and its history rows get `parent_skipped`, as in version 1.
- The v1 `gift_card_history` rows follow row 0, in file order. Each is read as `type: "transaction"`, `activation: false`. Any `type`, `order_number` or `activation` column in a version 1 file is ignored.
- Everything else (other sections, `settings`, `important`, row 2) is read exactly as in version 2.
- The `ImportReport` gives `format_version: 1`. The new investigation is stored in the current model, so its next export is version 2.

## `ImportReport`
```json
{
  "format_version": 2,
  "counts": {"rows_read": 40, "documents_imported": 37, "rows_skipped": 3},
  "problems": [
    {"severity": "error", "section": "gift_cards", "row": 12, "field": "gift_card_number",
     "code": "invalid_format", "message": "Must be 1-24 digits (looks like a spreadsheet number; card ending …0123 cannot be recovered)"},
    {"severity": "error", "section": "transactions", "row": 7, "field": null,
     "code": "duplicate_key", "message": "Duplicate of row 3 (Transaction 00482913 · 03-14-2026 · Store 042)"}
  ]
}
```
`format_version` is the version read from the file's marker (`1` or `2`). `severity` is `error` (the row was skipped) or `warning` (the row was imported). An `ImportReport` exists only for files with a valid marker, so it has no `valid_marker` field (removed by BD34). Other codes: `unknown_parent_ref`, `parent_skipped`, `missing_required`, `out_of_range`, `invalid_activation` (5.7, always an `error`), `invalid_setting`, `indistinct_styles` (5.9), `unknown_section` (5.10, always a `warning`). Settings problems use `section: "settings"`.

The non-dry-run response is `{investigation, report}` (201).

## Acceptance criteria
- [ ] CSV export:
  - Writes amounts as `-12.50` (not `'-12.50`, not `$`).
  - Prefixes free text that starts with `-`, `=`, `+` or `@` with `'`.
  - Writes all four transaction key columns.
  - Joins child rows through `parent_ref`.
- [ ] CSV import:
  - Parses `-25.50`, `-$25.50`, `$-25.50`, `(25.50)` and `1,250.00` correctly into cents.
  - Rejects `25.505`, `1e3`, and anything beyond ±99,999.99.
  - Reports a negative amount on a history row marked `activation` as `out_of_range`.
  - Strips one leading `'` from a cell.
  - Reports a transaction row with a blank `store_number` as `missing_required`, skips it and its payment rows (`parent_skipped`), imports the rest, and returns no error status.
- [ ] CSV export and import never change a sign.
- [ ] Import `dry_run=true` writes nothing. Proceeding (`dry_run=false`) on a file with the marker imports the valid rows into a new investigation.
- [ ] A file without the marker (including an empty file, or a `.csv` from another program) returns 422 with code `not_a_txnweave_file` for both `dry_run` values, and creates nothing. A marker row padded with trailing blank cells is accepted (BD34, 5.2).

- [ ] Export writes `important` on every document row and a 5-row `settings` section last.
- [ ] Importing a file with no `settings` section and no `important` column imports every valid document, with defaults and `false`, and reports no settings problem.
- [ ] A `settings` row `misc,purple,diamond` gives a `warning` with code `invalid_setting`, Misc keeps its default, and the documents still import. Two identical node styles give `indistinct_styles`, and all node styles revert to the defaults.
- [ ] Export, then import, keeps every `important` flag and every setting.
- [ ] Column layout (5.10):
  - Export writes row 2 as `investigation_name,<name>,exported_at,<ISO 8601 UTC>` (blank name cell for an unnamed investigation), then the seven sections in the 5.10 order, each with a blank row, a `section,<name>` row and the exact 5.10 header row.
  - Export numbers refs from 1 per type in 3.12 order, and writes payment and history rows in parent order, then row order.
  - Import names the new investigation from row 2. A file with a missing or malformed row 2 imports with no name and no problem.
  - Import of a section whose columns are reordered, or have an extra unknown column, gives the same result as the exported order.
  - A `transactions` header with no `date` column gives a `missing_required` problem (`field: "date"`) on every transaction row.
  - A `section,layout` block gives one `unknown_section` warning, its rows are skipped, and the other sections import.
  - Data rows before the first `section` row are ignored.
  - Export, then import, of an investigation with every document type, payments and history recreates the same documents, fields and row order.
- [ ] Format version 2 (BD42):
  - Export writes `TXNWEAVE_SAVE,format_version,2`, the 4-column `gift_cards` header and the 9-column `gift_card_history` header from 5.10, with blank cells for fields that don't apply to a row's `type`.
  - Export, then import, keeps each history row's `type`, `order_number` and `activation`, and the activation row's position.
  - A card whose history rows have no `activation` true (or two) is skipped with `invalid_activation`; its other rows get `parent_skipped`. Other documents still import.
  - A marker with version `3` returns 422 `not_a_txnweave_file`.
- [ ] Version 1 (5.11): a version 1 file whose `gift_cards` row has `activation_transaction_number,activation_date,activation_time,activation_store_number,activation_amount ($)` = `00470001,03-01-2026,10:12,042,100.00`, and one v1 history row `G1,00482913,03-14-2026,18:05,042,-25.00`, imports as a card with two `transaction` rows: row 0 `00470001` marked `activation` with `amount_cents: 10000`, then `00482913` with `-2500`. The report says `format_version: 1`. A negative `activation_amount ($)` gives `out_of_range` and the card is skipped.

## Course requirements
Traces: FR-04, FR-11, FR-13, FR-14, FR-19, FR-22, UC04, UC05, UC08 (full map in [../project/traceability.md](../project/traceability.md)). F8 (UC04 "sheet" wording) is still open.
