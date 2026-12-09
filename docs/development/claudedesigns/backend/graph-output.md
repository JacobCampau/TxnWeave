# Backend: Graph Output (Cytoscape elements)

- **Status:** Agreed (from `backend-graphing-design.md` v3, behavior section 4 and the `GraphOut` interface). Updated 2026-11-17 (user decisions): node and edge `important` (BD27), behaviors 4.3 and 4.4. Updated 2026-11-24 (user decision): saved node `position` (4.5, BD35). Updated 2026-12-09 (user decisions, found in testing): an `activated` edge may run Online Order → Gift Card, and a gift card node's date, time and store come from its activation history row (4.6, BD39, BD40). Second update 2026-12-09: an order activation row may give a store. Third update 2026-12-09 (found in testing): at most one edge between two nodes (4.1, edge fields, BD43).
- **Scope:** `services/graph_service.py` and `GET /api/investigations/{iid}/graph`: how saved documents, placeholders and merged links become Cytoscape nodes and edges, the `GraphOut` payload, every node and edge `data` field, the classes the backend sets, and the exact split of graph work between backend and frontend.
- **Master plan:** [../master-plan.md](../master-plan.md) (B13 card masking, G1)
- **Related:** [relationship-resolution.md](relationship-resolution.md) (produces the input), [api.md](api.md) (endpoint row), [../ui/investigation-page.md](../ui/investigation-page.md) (renders it: labels, styles, layout, PNG export)

## Non-goals
- PNG export. This happens entirely in the frontend (`cy.png()` in `ExportDialog`, [investigation-page](../ui/investigation-page.md) UI-7). The backend has no part in it.
- Computing graph layout (D8). The backend only returns positions the frontend saved earlier (4.5, [node-positions](node-positions.md)).

## Decisions
| # | Decision | Rationale | Alternatives considered |
|---|---|---|---|
| B12 | The graph endpoint returns **Cytoscape's element format**. The backend sets the classes. `graphMapper.ts` only builds label text | Keeps structure in the backend (G1) and presentation in the frontend | The frontend builds the graph |

## 4. Behavior
4.1 `GET .../graph` maps every saved document and placeholder to a Cytoscape node, and every merged edge (3.9) to a Cytoscape edge. **There is at most one edge between any two nodes** (BD43): links in opposite directions or of different kinds are already merged, with the kind `activated` > `used_in` > `related`. *(Amended 2026-12-09; it said "every merged link to an edge".)*
4.2 An empty investigation returns 200 with empty `nodes` and `edges`.
4.3 **Node importance (BD27):** `data.important` copies the document's flag. Placeholders are always `false`. Important nodes get the class `important`.
4.4 **Edge importance (BD27):** after merging (3.9), `data.important` is `true` exactly when both the source and the target nodes have `important: true`. It is computed in `build_graph` on every call and never stored. It doesn't depend on `kind`, `status` or `match`, but it can't be true when either end is a placeholder. Important edges get the class `important`. Settings (colors and shapes) are **not** part of `GraphOut` (BD31).
4.5 **Saved positions (BD35):** `build_graph(resolution, docs, positions)` takes the investigation's stored positions as `dict[str, tuple[float, float]]` (node ID to x, y) and stays pure. A node whose ID is in `positions` gets an element-level `"position": {"x": ..., "y": ...}` next to `data` and `classes` (Cytoscape reads this field natively). A node with no saved position has no `position` key. Positions for IDs that aren't nodes in this response are ignored (8.4). `position` never affects ordering, `counts` or any other field.

4.6 **Gift Card history rows (BD39, BD40).** An `activated` edge runs Transaction → Gift Card or **Online Order → Gift Card**. A `used_in` edge runs Gift Card → Transaction, Online Order or Misc. Both keep the existing classes (`activated`, `used-in`), so no new style is needed. A gift card node's `date`, `time` and `store_number` come from its history row marked `activation: true`. This applies to both row types: for an order row, `store_number` is that row's store, which may be `null`. All three are `null` on a Gift Card placeholder (it has no activation row, 3.7).

Ordering follows [relationship-resolution](relationship-resolution.md) 3.12 (determinism).

## `GraphOut`
```json
{
  "investigation_id": 1,
  "generated_at": "2026-11-17T15:04:05Z",
  "counts": {"nodes": 3, "edges": 2, "incomplete_nodes": 0},
  "elements": {
    "nodes": [
      {"data": {"id": "12", "document_id": "12", "node_type": "transaction", "status": "complete",
                "display_key": "00482913", "date": "2026-03-14", "time": "18:05",
                "store_number": "042", "register_number": "003"},
       "classes": "transaction", "position": {"x": 140.5, "y": -32.0}},
      {"data": {"id": "13", "document_id": "13", "node_type": "transaction", "status": "complete",
                "display_key": "00482913", "date": "2026-03-14", "time": "18:20",
                "store_number": "042", "register_number": "007"},
       "classes": "transaction"},
      {"data": {"id": "15", "document_id": "15", "node_type": "gift_card", "status": "complete",
                "display_key": "…0123", "date": "2026-02-01", "time": "10:00",
                "store_number": "042", "register_number": null},
       "classes": "gift-card"}
    ],
    "edges": [
      {"data": {"id": "e-used_in-15-12", "source": "15", "target": "12", "kind": "used_in",
                "status": "incomplete", "match": "ambiguous", "refs": ["gift_card_history"], "ref_count": 1},
       "classes": "used-in incomplete ambiguous"},
      {"data": {"id": "e-used_in-15-13", "source": "15", "target": "13", "kind": "used_in",
                "status": "incomplete", "match": "ambiguous", "refs": ["gift_card_history"], "ref_count": 1},
       "classes": "used-in incomplete ambiguous"}
    ]
  }
}
```

## Node `data` fields
| Field | Type | Meaning |
|---|---|---|
| `id` | `DocumentId` | Equal to `document_id` |
| `document_id` | `DocumentId` | Used for `GET .../documents/{id}` and "Edit in Documents" |
| `node_type` | `DocumentType` | |
| `status` | `DocumentStatus` | |
| `display_key` | `string` | Transaction or order number, `…` plus the last 4 card digits, or the Misc name |
| `date`, `time` | `string \| null` | The main date and time (for a gift card, the date and time of its activation history row, 4.6) |
| `store_number` | `string \| null` | Transaction store, the gift card's activation-row store (either row type, may be `null`), or order pickup store |
| `register_number` | `string \| null` | Transactions only |
| `important` | `bool` | 4.3. Example nodes above omit it for brevity; it is always present |

## Edge `data` fields
`id` (`e-<kind>-<source>-<target>`, using the winning kind and its direction, BD43), `source`, `target`, `kind`, `status`, `match` (`"exact" | "ambiguous"`), `refs: string[]` (every ref between the pair, in either direction, sorted), `ref_count: int` (all links between the pair), `important: bool` (4.4, always present).

Example (BD43): Transaction `12` paid with card `15`, and card `15`'s activation row is Transaction `12`: one edge `{"id": "e-activated-12-15", "source": "12", "target": "15", "kind": "activated", "status": "complete", "match": "exact", "refs": ["gift_card_activation","payment"], "ref_count": 2}`, classes `activated`.

## Classes
- Nodes: `transaction`, `gift-card`, `online-order` or `misc`, plus `incomplete` or `important` when they apply. They never both apply.
- Edges: `activated`, `used-in` or `related`, plus `incomplete` when it applies, plus `ambiguous` when `match` is ambiguous, plus `important` (4.4). The UI styles only `incomplete`, so ambiguous edges are dashed like any incomplete edge (BD15). `ambiguous` stays in the data in case a style is wanted later.

## Frontend vs backend split (B12)
| Concern | Where |
|---|---|
| Nodes, placeholders, matching, ambiguity, edges, merging, status, classes, card masking, `title`, node and edge `important` | Backend |
| Building the per-type color and shape stylesheet from `GET .../settings` (BD31) | `cytoscapeConfig.ts` |
| Node label text (`TXN 00482913` plus a distinguishing store suffix if follow-up F1 is approved, `GC …0123`, `ORD …`, Misc name, " (incomplete)"), edge label text from `kind` | `graphMapper.ts` |
| Styles, layout (including where new nodes go and when positions are saved, D8, D38), PNG export, label toggle | `cytoscapeConfig.ts` / components |
| Storing and returning node positions (BD35 to BD37) | Backend ([node-positions](node-positions.md)) |
| `MM-DD-YYYY` ↔ ISO, `HHMM` ↔ `HH:MM` (D17) and `$` ↔ signed cents conversion in forms | Frontend form code |

Note: F1 has since been approved and applied (the store suffix rule is in [../ui/investigation-page.md](../ui/investigation-page.md)). See [../design-history.md](../design-history.md).

## Acceptance criteria
- [ ] `GET /graph` on an empty investigation returns 200 with empty lists.
- [ ] The same data gives identical `elements` across two calls.

Also see `sample-graph.json` in [build-plan.md](build-plan.md) step 7.

- [ ] No two edges in `elements.edges` share the same unordered `{source, target}` pair (BD43). The example above gives exactly one edge between `12` and `15`.
- [ ] With A and B important and C not, the A–B edge has `important: true` and class `important`, and the A–C edge does not. Un-marking A makes A–B `false` on the next call.
- [ ] An edge to a placeholder is never important.
- [ ] A card activated by Online Order `88812345` gives an edge with `source` = the order's node ID, `target` = the card's, `kind: "activated"` and class `activated`. The card node's `date`, `time` and `store_number` are that row's (`store_number: "017"` when the row has store 017, `null` when it is blank).
- [ ] With positions for nodes `"12"` and `"ph-gift_card-000000000000"` (not in the graph), node 12 has `position` and no other node has one. The same data and positions give identical `elements` across two calls.

## Course requirements
Traces: FR-02, FR-04, FR-08, FR-10, FR-14, FR-15, FR-18, UC06, UC07 (full map in [../project/traceability.md](../project/traceability.md)).
