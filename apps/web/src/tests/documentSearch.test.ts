import { describe, expect, it } from "vitest";
import { DEFAULT_LIST_VIEW, filterAndSort, matchesQuery, type ListView } from "../documents/documentSearch";
import type { ListedDocument } from "../types/document";

const CARD = "6006491234567890123";

const card: ListedDocument = {
    id: "1", type: "gift_card", status: "complete", title: "Gift Card …0123", notes: null, important: true,
    referenced_by: [], gift_card_number: CARD,
    history: [
        {
            type: "online_order", transaction_number: null, order_number: "88812345", date: "2026-06-20", time: "09:30",
            store_number: "017", amount_cents: -2000, activation: false,
        },
        {
            type: "transaction", transaction_number: "11112222", order_number: null, date: "2026-05-01", time: "09:41",
            store_number: "042", amount_cents: 5000, activation: true,
        },
    ],
};
const paidWithCard: ListedDocument = {
    id: "2", type: "transaction", status: "complete", title: "Transaction 00482913 · 03-14-2026 · Store 042",
    notes: "Paid by a man in a red hat", important: false, referenced_by: [],
    transaction_number: "00482913", date: "2026-03-14", time: "18:05", store_number: "042", register_number: null,
    payments: [{ type: "gift_card", gift_card_number: CARD, amount_cents: 2500 }],
};
const cash: ListedDocument = {
    id: "3", type: "transaction", status: "complete", title: "Transaction 55550000 · 01-02-2026 · Store 051",
    notes: null, important: false, referenced_by: [],
    transaction_number: "55550000", date: "2026-01-02", time: "10:00", store_number: "051", register_number: "003",
    payments: [{ type: "cash", gift_card_number: null, amount_cents: 2500 }],
};
const placeholder: ListedDocument = {
    id: "ph-online_order-0123456789ab", type: "online_order", status: "incomplete", title: "Online Order 88",
    referenced_by: [], order_number: "88", placed_date: null, placed_time: null, pickup_store_number: null, payments: [],
};
const docs = [card, paidWithCard, cash, placeholder];

const view = (change: Partial<ListView> = {}): ListView => ({ ...DEFAULT_LIST_VIEW, ...change });
const ids = (list: ListedDocument[]) => list.map((doc) => doc.id);

describe("gift card history rows", () => {
    it("searches the transaction and order numbers on every history row", () => {
        expect(ids(filterAndSort(docs, view({ query: "88812345" })))).toEqual(["1"]);
        expect(ids(filterAndSort(docs, view({ query: "11112222" })))).toEqual(["1"]);
    });

    it("searches only the Activation row's store", () => {
        expect(ids(filterAndSort(docs, view({ query: "017" })))).toEqual([]); // a non-activation row's store
        expect(matchesQuery(card, "042")).toBe(true);
    });

    it("dates the card by its Activation row, not its first row", () => {
        // The Activation row is 05-01-2026; the order row (06-20-2026) would sort it first.
        expect(ids(filterAndSort(docs, view({ sort: "date-desc" })))).toEqual(["1", "2", "3", placeholder.id]);
        expect(matchesQuery(card, "05-01-2026")).toBe(true);
    });
});

describe("keyword search", () => {
    it("finds a card by its last 4 digits, and every document that paid with it", () => {
        expect(ids(filterAndSort(docs, view({ query: "0123" }))).sort()).toEqual(["1", "2"]);
    });

    it("needs every word, but each word may match a different field", () => {
        expect(matchesQuery(paidWithCard, "RED 042")).toBe(true); // notes + store
        expect(matchesQuery(paidWithCard, "red 051")).toBe(false);
    });

    it("searches dates in MM-DD-YYYY form and never amounts", () => {
        expect(matchesQuery(cash, "01-02-2026")).toBe(true);
        expect(matchesQuery(cash, "2026-01-02")).toBe(false);
        expect(matchesQuery(cash, "25.00")).toBe(false);
        expect(matchesQuery(cash, "2500")).toBe(false);
    });

    it("doesn't match across the end of one field and the start of the next", () => {
        // The cash document has store "051" followed by register "003": "051003" is in neither.
        expect(matchesQuery(cash, "051003")).toBe(false);
    });
});

describe("filters", () => {
    it("filter by status", () => {
        expect(ids(filterAndSort(docs, view({ status: "incomplete" })))).toEqual([placeholder.id]);
        expect(ids(filterAndSort(docs, view({ status: "complete" }))).sort()).toEqual(["1", "2", "3"]);
    });

    it("combine type, Important only and search with AND", () => {
        expect(ids(filterAndSort(docs, view({ importantOnly: true })))).toEqual(["1"]);
        expect(ids(filterAndSort(docs, view({ importantOnly: true, types: ["transaction"] })))).toEqual([]);
        expect(ids(filterAndSort(docs, view({ types: ["transaction"], query: "0123" })))).toEqual(["2"]);
    });
});

describe("sort", () => {
    it("puts documents with no date last in both date orders", () => {
        expect(ids(filterAndSort(docs, view({ sort: "date-desc" })))).toEqual(["1", "2", "3", placeholder.id]);
        expect(ids(filterAndSort(docs, view({ sort: "date-asc" })))).toEqual(["3", "2", "1", placeholder.id]);
    });

    it("sorts by title, with incomplete documents mixed in", () => {
        expect(ids(filterAndSort(docs, view()))).toEqual(["1", placeholder.id, "2", "3"]);
    });
});
