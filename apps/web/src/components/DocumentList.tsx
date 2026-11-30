import type { ChangeEvent } from "react";
import { documentDate } from "../documents/documentDate";
import {
    DEFAULT_LIST_VIEW,
    SORT_OPTIONS,
    filterAndSort,
    isFiltered,
    type ListView,
    type SortOrder,
    type StatusFilter,
} from "../documents/documentSearch";
import { toDisplayDate } from "../documents/fieldRules";
import { DOCUMENT_TYPES, DOCUMENT_TYPE_LABELS, type DocumentType, type ListedDocument } from "../types/document";
import type { InvestigationSettings } from "../types/settings";
import { NodePreview } from "./StylePreview";

interface DocumentListProps {
    documents: ListedDocument[]; // saved documents and incomplete nodes together
    settings: InvestigationSettings; // for the type icons: the node's color and shape (UI-11)
    view: ListView; // search, filters and sort, held by App (UI-28)
    onViewChange: (view: ListView) => void;
    selectedId: string | null;
    onSelect: (id: string) => void;
    onNew: (type: DocumentType) => void;
}

const STATUS_OPTIONS: { value: StatusFilter; label: string }[] = [
    { value: "all", label: "All" },
    { value: "complete", label: "Complete" },
    { value: "incomplete", label: "Incomplete" },
];

// The list pane of the Documents page: the "New document" type dropdown (UI-10), the search box,
// filters and sort (D33, UI-28), the incomplete count, and the documents with their badges
// (UI-11). Clicking an item opens it (UI-12).
export default function DocumentList({ documents, settings, view, onViewChange, selectedId, onSelect, onNew }: DocumentListProps) {
    // The count always covers the whole investigation, not only what the filters show.
    const incompleteCount = documents.filter((doc) => doc.status === "incomplete").length;
    const shown = filterAndSort(documents, view);
    const filtered = isFiltered(view);

    function update(change: Partial<ListView>) {
        onViewChange({ ...view, ...change });
    }

    function toggleType(type: DocumentType) {
        const types = view.types.includes(type) ? view.types.filter((t) => t !== type) : [...view.types, type];
        update({ types });
    }

    // Choosing a type opens its form. The dropdown always shows "New document…" again
    // afterwards (its value stays ""), so the same type can be chosen twice in a row.
    function handleChoose(event: ChangeEvent<HTMLSelectElement>) {
        const type = event.target.value as DocumentType | "";
        if (type !== "") {
            onNew(type);
        }
    }

    return (
        <>
            <div className="document-list__header">
                <h2>Documents</h2>
                <select
                    className="new-document-select"
                    aria-label="New document"
                    value=""
                    onChange={handleChoose}
                >
                    <option value="" disabled>
                        New document…
                    </option>
                    {DOCUMENT_TYPES.map((type) => (
                        <option key={type} value={type}>
                            {DOCUMENT_TYPE_LABELS[type]}
                        </option>
                    ))}
                </select>
            </div>

            {documents.length > 0 && (
                <div className="document-list__controls">
                    {/* The text stays in app state only: never in the URL or browser storage (D33). */}
                    <input
                        type="search"
                        className="form-field__input"
                        aria-label="Search documents"
                        placeholder="Search documents"
                        autoComplete="off"
                        value={view.query}
                        onChange={(event) => update({ query: event.target.value })}
                    />
                    <fieldset className="document-list__filters">
                        <legend>Type</legend>
                        {DOCUMENT_TYPES.map((type) => (
                            <label key={type}>
                                <input
                                    type="checkbox"
                                    checked={view.types.includes(type)}
                                    onChange={() => toggleType(type)}
                                />
                                {DOCUMENT_TYPE_LABELS[type]}
                            </label>
                        ))}
                    </fieldset>
                    <fieldset className="document-list__filters">
                        <legend>Status</legend>
                        {STATUS_OPTIONS.map((option) => (
                            <label key={option.value}>
                                <input
                                    type="radio"
                                    name="document-status"
                                    checked={view.status === option.value}
                                    onChange={() => update({ status: option.value })}
                                />
                                {option.label}
                            </label>
                        ))}
                        <label>
                            <input
                                type="checkbox"
                                checked={view.importantOnly}
                                onChange={(event) => update({ importantOnly: event.target.checked })}
                            />
                            Important only
                        </label>
                    </fieldset>
                    <label className="document-list__sort">
                        Sort
                        <select value={view.sort} onChange={(event) => update({ sort: event.target.value as SortOrder })}>
                            {SORT_OPTIONS.map((option) => (
                                <option key={option.value} value={option.value}>
                                    {option.label}
                                </option>
                            ))}
                        </select>
                    </label>
                </div>
            )}

            {(incompleteCount > 0 || filtered) && (
                <p className="document-list__count">
                    {filtered && `Showing ${shown.length} of ${documents.length}`}
                    {filtered && incompleteCount > 0 && " · "}
                    {incompleteCount > 0 && `${incompleteCount} incomplete`}
                </p>
            )}

            {documents.length === 0 ? (
                <p>No documents yet – create one to begin</p>
            ) : shown.length === 0 ? (
                <div className="document-list__no-match">
                    <p>No documents match</p>
                    <button
                        type="button"
                        className="button button--secondary"
                        onClick={() => onViewChange({ ...DEFAULT_LIST_VIEW, sort: view.sort })}
                    >
                        Clear search and filters
                    </button>
                </div>
            ) : (
                <ul className="document-list">
                    {shown.map((doc) => {
                        const isSelected = doc.id === selectedId;
                        const isIncomplete = doc.status === "incomplete";
                        const date = documentDate(doc);
                        const style = settings.node_styles[doc.type];
                        const classes = ["document-list__item"];
                        if (isSelected) classes.push("document-list__item--selected");
                        if (isIncomplete) classes.push("document-list__item--incomplete");
                        return (
                            <li key={doc.id}>
                                <button
                                    type="button"
                                    className={classes.join(" ")}
                                    aria-current={isSelected ? "true" : undefined}
                                    onClick={() => onSelect(doc.id)}
                                >
                                    <span className="document-list__type">
                                        <NodePreview color={style.color} shape={style.shape} size={16} />
                                        {DOCUMENT_TYPE_LABELS[doc.type]}
                                        {isIncomplete && <span className="badge badge--incomplete">Incomplete</span>}
                                        {doc.status === "complete" && doc.important && (
                                            <span className="badge badge--important">Important</span>
                                        )}
                                    </span>
                                    <span className="document-list__title">{doc.title}</span>
                                    <span className="document-list__date">{date ? toDisplayDate(date) : "No date"}</span>
                                </button>
                            </li>
                        );
                    })}
                </ul>
            )}
        </>
    );
}
