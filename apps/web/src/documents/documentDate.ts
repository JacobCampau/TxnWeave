import { activationRow, type ListedDocument } from "../types/document";

// The document's main date as ISO, for the list: Transaction date, the date of the Gift
// Card's Activation history row, Online Order placed date, or Misc date. null when an
// incomplete node doesn't know it (an incomplete Gift Card has no Activation row).
export function documentDate(doc: ListedDocument): string | null {
    if (doc.status === "incomplete") {
        if (doc.type === "transaction") return doc.date;
        if (doc.type === "online_order") return doc.placed_date;
        return null;
    }
    switch (doc.type) {
        case "transaction":
            return doc.date;
        case "gift_card":
            return activationRow(doc)?.date ?? null;
        case "online_order":
            return doc.placed_date;
        case "misc":
            return doc.date;
    }
}
