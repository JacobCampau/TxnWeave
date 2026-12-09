import { activationRow, DOCUMENT_TYPES, type DocumentType, type ListedDocument } from "../types/document";
import { documentDate } from "./documentDate";
import { toDisplayDate } from "./fieldRules";

// Search, filters and sort for the Documents list. Everything runs in the browser
// over the list already loaded from GET .../documents. The search text is never put in the URL,
// stored, or sent to the server, so typed card numbers stay out of URLs and logs.

export type SortOrder = "title-asc" | "title-desc" | "date-desc" | "date-asc";
export type StatusFilter = "all" | "complete" | "incomplete";

// What the list is showing. App holds it, so it survives switching pages and resets when a
// different investigation becomes active.
export interface ListView {
    query: string;
    types: DocumentType[]; // the types shown; all by default
    status: StatusFilter;
    importantOnly: boolean;
    sort: SortOrder;
}

export const DEFAULT_LIST_VIEW: ListView = {
    query: "",
    types: [...DOCUMENT_TYPES],
    status: "all",
    importantOnly: false,
    sort: "title-asc",
};

export const SORT_OPTIONS: { value: SortOrder; label: string }[] = [
    { value: "title-asc", label: "Title A–Z" },
    { value: "title-desc", label: "Title Z–A" },
    { value: "date-desc", label: "Date newest" },
    { value: "date-asc", label: "Date oldest" },
];

// True when any search text or filter differs from the defaults ("Clear search and filters").
export function isFiltered(view: ListView): boolean {
    return (
        view.query.trim() !== "" ||
        view.types.length !== DOCUMENT_TYPES.length ||
        view.status !== "all" ||
        view.importantOnly
    );
}

// ---- Keyword search ----

function dateText(iso: string | null | undefined): string | null {
    return iso ? toDisplayDate(iso) : null; // dates are searched in MM-DD-YYYY form
}

// The searchable fields of one document. Amounts are never included.
export function searchFields(doc: ListedDocument): string[] {
    const fields: (string | null | undefined)[] = [doc.title];
    if (doc.status === "complete") fields.push(doc.notes);

    switch (doc.type) {
        case "transaction":
            fields.push(doc.transaction_number, doc.store_number, dateText(doc.date));
            if (doc.status === "complete") fields.push(doc.register_number);
            fields.push(...doc.payments.map((p) => p.gift_card_number));
            break;
        case "gift_card":
            fields.push(doc.gift_card_number);
            // Every row's numbers and date. Of the stores, only the Activation row's is searched.
            for (const entry of doc.history) fields.push(entry.transaction_number, entry.order_number, dateText(entry.date));
            fields.push(activationRow(doc)?.store_number);
            break;
        case "online_order":
            // An incomplete order may know its placed date, pickup store and payments (prefilled).
            fields.push(doc.order_number, doc.pickup_store_number, dateText(doc.placed_date));
            fields.push(...doc.payments.map((p) => p.gift_card_number));
            if (doc.status === "complete") fields.push(doc.customer_city, doc.customer_state);
            break;
        case "misc":
            fields.push(doc.name, doc.transaction_number, doc.order_number, dateText(doc.date));
            fields.push(...doc.payments.map((p) => p.gift_card_number));
            break;
    }
    return fields.filter((field): field is string => typeof field === "string" && field !== "");
}

// Case-insensitive. Every space-separated word must be found somewhere in one of the fields,
// but different words may match different fields.
export function matchesQuery(doc: ListedDocument, query: string): boolean {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    if (words.length === 0) return true;
    // Fields are joined with a newline, which a word can never contain, so a word can't match
    // across the end of one field and the start of the next.
    const haystack = searchFields(doc).join("\n").toLowerCase();
    return words.every((word) => haystack.includes(word));
}

// ---- Sort ----

// Title A–Z. Ties sort by ID, so the order never jumps around.
function byTitle(a: ListedDocument, b: ListedDocument): number {
    return a.title.localeCompare(b.title) || a.id.localeCompare(b.id, undefined, { numeric: true });
}

// Incomplete documents are sorted in with the rest, not pinned to the top. Documents with
// no known date go last in both date orders. ISO dates compare correctly as plain strings.
export function comparerFor(order: SortOrder) {
    return (a: ListedDocument, b: ListedDocument): number => {
        if (order === "title-asc") return byTitle(a, b);
        if (order === "title-desc") return byTitle(b, a);

        const dateA = documentDate(a);
        const dateB = documentDate(b);
        if (dateA === null || dateB === null) {
            if (dateA === dateB) return byTitle(a, b);
            return dateA === null ? 1 : -1;
        }
        const byDate = order === "date-asc" ? dateA.localeCompare(dateB) : dateB.localeCompare(dateA);
        return byDate || byTitle(a, b);
    };
}

// ---- Everything together ----

// All filters and the search combine with AND.
export function filterAndSort(docs: readonly ListedDocument[], view: ListView): ListedDocument[] {
    return docs
        .filter((doc) => view.types.includes(doc.type))
        .filter((doc) => view.status === "all" || doc.status === view.status)
        .filter((doc) => !view.importantOnly || (doc.status === "complete" && doc.important))
        .filter((doc) => matchesQuery(doc, view.query))
        .sort(comparerFor(view.sort));
}
