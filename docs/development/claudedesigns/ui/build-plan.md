# UI: Build Plan

- **Status:** Agreed (from `page-and-ui-layout.md` v2, "Implementation guidance"). Updated 2026-11-17 (user decisions): steps tagged by wave (P1), and new steps for rename and delete (D29, D30), the settings page (D26 to D28), importance (D31, D32) and document search (D33). Updated 2026-11-23: steps 8, 8a and 10 follow the activity diagrams (D34 to D37, UI-30 to UI-35). Updated 2026-11-24: `@types/cytoscape` removed from the dependencies (`cytoscape` ≥3.35 ships its own types). Updated 2026-11-24: step 14, saved node positions (D8, D38, UI-36 to UI-38); step 10 now restores saved positions after Export (D36). Updated 2026-12-09: step 15, the Gift Card history rows with the Activation radio and Type select (D39, UI-39), a Wave 1 correction found in testing.
- **Scope:** Frontend dependencies to add and the suggested order of small, reviewable steps for building the UI across all UI feature docs.
- **Master plan:** [../master-plan.md](../master-plan.md)
- **Related:** [color-system.md](color-system.md), [app-shell.md](app-shell.md), [investigation-page.md](investigation-page.md), [documents-page.md](documents-page.md), [settings-page.md](settings-page.md), [../backend/build-plan.md](../backend/build-plan.md)

## Dependencies to add
`react-router-dom`, `cytoscape` (≥3.35).

Don't add `@types/cytoscape`. `cytoscape` 3.35 ships its own TypeScript definitions (`index.d.ts`, the `"types"` field in its `package.json`), so the separate package is redundant and can conflict with them.

## Where code lives
Components go in `apps/web/src/components/` unless another path is given. Pages are in `src/pages/`, graph config in `src/graph/`, styles in `src/styles/`. `src/styles/palette.ts` (new) + `global.css` are the only places hex colors may appear. Each UI doc lists its own components; `EdgeEditor.tsx` is removed (D2).

## Suggested order (small, reviewable steps)
Each step is tagged with its wave (P1) and the requirements it serves.

| # | Wave | Step | FRs |
|---|---|---|---|
| 1 | Wave 1 | `palette.ts`, the CSS tokens in `global.css`, and base styles (body, buttons, inputs, focus ring) | FR-02 |
| 2 | Wave 1 | Router (`/`, `/documents`, `/settings`), app shell and TopBar with the three tabs and inline Rename (D30, UI-25). Rename the pages and delete EdgeEditor | FR-01, FR-02 |
| 3 | Wave 1 | DocumentsPage split layout and DocumentList (type filter, D13 sort), using mock data | UC02, FR-07 |
| 4 | Wave 1 | NodeEditor, one form type at a time, with the masked and digits-only inputs and validation | FR-03 to FR-07, FR-12 |
| 5 | Wave 1 | GraphCanvas with mock elements, `buildStylesheet` using the **default** styles (D9), and the empty state | FR-02, FR-08, FR-10, FR-20 |
| 6 | Wave 1 | PropertyPanel and the `?doc` deep link | FR-09, UC03 |
| 7 | Wave 1 | GraphToolbar: fit, zoom, re-layout, edge-label toggle | FR-10 |
| 8 | Wave 1 | StartDialog and the start flow (D34: shown on every open, Resume row UI-30, land on `/`), Save/Load with the CSV load checks (D35, UI-31), ConfirmDialog, toasts, the error banner and LoadReportDialog ("Load documents" / "Cancel", UI-17), wired to the backend | FR-01, FR-11, FR-18 (also FR-19 early) |
| 8a | Wave 1 | Documents page diagram details: Save disabled with no changes (UI-34), delete details (UI-35) | FR-07, FR-12 |
| 9 | Wave 1 | SettingsPage shell (D26) with **Delete investigation** (D29, UI-24) | FR-01 |
| 10 | Wave 2 | ExportDialog with the live orientation preview, no dragging while open, and position restore after both Export and Cancel (D36, UI-32), and the Legend checkbox and `GraphLegend` overlay (D37, UI-33) | FR-17, FR-21, UC09 |
| 11 | Wave 2 | Importance: the PropertyPanel checkbox (D31, UI-26), the form checkbox and list badge (D32, UI-27), and the important node and edge styles | FR-14, FR-15, UC06, UC07 |
| 12 | Wave 2 | Document search: `documentSearch.ts`, the search box, the status and Important-only filters, date sort rules (D33, UI-28) | FR-16 |
| 13 | Wave 2 | Appearance: AppearanceTable, StylePreview, Save and Reset (D27, D28, UI-21 to UI-23). `buildStylesheet` and the legend read the settings (UI-29) | FR-13, UC08 |
| 14 | Wave 2 | Saved node positions, after backend step 13: (a) `position?: {x, y}` on graph node types, `putLayout` / `patchLayout` in `graphApi.ts`, and applying saved positions on load with the first-open full layout and `PUT` (UI-38 steps 1, 2, 4, 5). (b) The drag-save batch (UI-36). (c) `src/graph/placement.ts` for new nodes and the `PATCH` (D38, UI-38 step 3). (d) The Re-layout confirm and `PUT` (UI-37) | FR-10, FR-18 (weak) |
| 15 | Wave 1 (correction, found in testing after Waves 1 and 2 were built) | Gift Card history rows, after backend step 14. (a) `types/document.ts`: the BD38 history row type (`type`, `transaction_number`, `order_number`, …, `activation`); no `activation` object on Gift Cards. (b) `GiftCardForm.tsx`: remove the Activation fieldset; each history row gets the Activation radio and the Type select, with the number-field swap, Store on both row types, the starting row and "+ Add history row" (D39, UI-39). (c) `fieldRules.ts`: the "Mark one history row as the activation." and negative activation amount errors (UI-39). (d) `PropertyPanel.tsx`: typed rows and the "Activation" label (UI-6). (e) `documentDate.ts` and `documentSearch.ts`: date from the Activation row, order numbers on history rows searched (UI-28), with new cases in `documentSearch.test.ts`. (f) `GiftCardForm.tsx` layout: the fixed-width left Activation column with one header, row fields wrapping in their own area to the right (D39 as amended, UI-39) | FR-04, FR-09, FR-12, FR-16, UC02 |
| — | Future | IAM user menu (FR-23), FR-25 / UC10 gift card history view, FR-27, open follow-ups F7, F9 (NQ-8), S-1, and F22 (positions in the CSV) | — |

## Acceptance criteria
- [ ] Every Wave 1 step is complete before the assignment's Wave 1 milestone, and each Wave 2 step has at least been started (P1).
