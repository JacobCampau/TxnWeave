import {
    addError,
    checkDate,
    checkDigits,
    checkHistoryAmount,
    checkText,
    checkTime,
    centsToText,
    fromTime24,
    NO_ACTIVATION,
    optional,
    optionalCents,
    toDisplayDate,
    toIsoDate,
    toTime24,
    type Errors,
} from "../../documents/fieldRules";
import {
    HISTORY_ROW_TYPES,
    HISTORY_ROW_TYPE_LABELS,
    type GiftCardDoc,
    type GiftCardHistoryEntry,
    type GiftCardPlaceholder,
    type HistoryRowType,
} from "../../types/document";
import FormShell from "./FormShell";
import { newRowKey } from "./PaymentRows";
import ImportantField from "./ImportantField";
import TextField from "./TextField";
import { useDocumentForm, type DocumentFormProps, type ValidationResult } from "./useDocumentForm";

// A history row as typed. `key` works like PaymentDraft.key. `number` is the transaction
// number on a Transaction row and the order number on an Online order row.
interface HistoryDraft {
    key: number;
    type: HistoryRowType;
    number: string;
    date: string; // MM-DD-YYYY as typed
    time: string;
    store_number: string;
    amount: string;
    activation: boolean;
}

interface GiftCardDraft {
    gift_card_number: string;
    history: HistoryDraft[];
    important: boolean;
    notes: string;
}

// The "mark one row as the activation" error is keyed to this id. It belongs to the first
// row's Activation radio, or to "+ Add history row" when there are no rows, so Save moves
// focus there.
const ACTIVATION_ID = "gc-activation";
const ADD_ROW_ID = "gc-history-add";

function emptyHistoryRow(activation = false): HistoryDraft {
    return { key: newRowKey(), type: "transaction", number: "", date: "", time: "", store_number: "", amount: "", activation };
}

// A new card starts with one empty Transaction row, already marked as the activation.
function emptyDraft(): GiftCardDraft {
    return { gift_card_number: "", history: [emptyHistoryRow(true)], important: false, notes: "" };
}

// A saved Gift Card back as typed text, for editing.
function toDraft(doc: GiftCardDoc): GiftCardDraft {
    return {
        gift_card_number: doc.gift_card_number,
        history: doc.history.map(historyToDraft),
        important: doc.important,
        notes: doc.notes ?? "",
    };
}

// An incomplete Gift Card: the number and one history row per Transaction or Online Order
// that paid with it, already in card view. None is marked: nothing says how the card was
// activated, so the form asks for it straight away.
function prefillToDraft(placeholder: GiftCardPlaceholder): GiftCardDraft {
    return {
        gift_card_number: placeholder.gift_card_number,
        history: placeholder.history.map(historyToDraft),
        important: false,
        notes: "",
    };
}

function historyToDraft(entry: GiftCardHistoryEntry): HistoryDraft {
    return {
        key: newRowKey(),
        type: entry.type,
        number: (entry.type === "transaction" ? entry.transaction_number : entry.order_number) ?? "",
        date: toDisplayDate(entry.date),
        time: fromTime24(entry.time),
        store_number: entry.store_number ?? "",
        amount: centsToText(entry.amount_cents),
        activation: entry.activation,
    };
}

function validate(draft: GiftCardDraft): ValidationResult {
    const errors: Errors = {};
    addError(errors, "gc-number", checkDigits(draft.gift_card_number, 24, true));

    // Exactly one row must be the activation. The radios allow at most one; this catches none.
    const marked = draft.history.filter((row) => row.activation).length;
    if (marked !== 1) {
        addError(errors, ACTIVATION_ID, NO_ACTIVATION);
    }

    const history: GiftCardHistoryEntry[] = draft.history.map((row) => {
        const id = `history-${row.key}`;
        addError(errors, `${id}-number`, checkDigits(row.number, 8, true));
        addError(errors, `${id}-date`, checkDate(row.date, true));
        addError(errors, `${id}-time`, checkTime(row.time, true));
        addError(errors, `${id}-store`, checkDigits(row.store_number, 3, false));
        addError(errors, `${id}-amount`, checkHistoryAmount(row.amount, row.activation));
        // Only used when there are no errors, so toIsoDate gets a valid date.
        const number = row.number.trim();
        return {
            type: row.type,
            transaction_number: row.type === "transaction" ? number : null,
            order_number: row.type === "online_order" ? number : null,
            date: row.date.trim() === "" ? "" : toIsoDate(row.date),
            time: toTime24(row.time),
            store_number: optional(row.store_number),
            amount_cents: optionalCents(row.amount),
            activation: row.activation,
        };
    });

    addError(errors, "notes", checkText(draft.notes, false, 10_000));

    if (Object.keys(errors).length > 0) {
        return { errors, doc: null };
    }
    return {
        errors,
        doc: {
            type: "gift_card",
            gift_card_number: draft.gift_card_number.trim(),
            history,
            important: draft.important,
            notes: optional(draft.notes),
        },
    };
}

export default function GiftCardForm({
    initial,
    prefill,
    onSave,
    onCancel,
    onDelete,
    onDirtyChange,
}: DocumentFormProps<GiftCardDoc, GiftCardPlaceholder>) {
    const { draft, setField, errors, shell } = useDocumentForm({
        initialDraft: () => (initial ? toDraft(initial) : prefill ? prefillToDraft(prefill) : emptyDraft()),
        validate,
        onSave,
        onDirtyChange,
        isPlaceholder: prefill !== undefined,
    });

    function updateHistoryRow(key: number, changes: Partial<HistoryDraft>) {
        setField(
            "history",
            draft.history.map((row) => (row.key === key ? { ...row, ...changes } : row)),
        );
    }

    // Changing the type clears the number, whose meaning changed. Store stays: both types have one.
    function changeType(key: number, type: HistoryRowType) {
        updateHistoryRow(key, { type, number: "" });
    }

    // Marking a row un-marks every other row. The activation error and the amount rule of the
    // rows that changed are re-checked straight away, not only on the next Save.
    function markActivation(key: number) {
        const previous = draft.history.find((row) => row.activation);
        setField(
            "history",
            draft.history.map((row) => ({ ...row, activation: row.key === key })),
        );
        shell.onFieldBlur(ACTIVATION_ID);
        shell.onFieldBlur(`history-${key}-amount`);
        if (previous) shell.onFieldBlur(`history-${previous.key}-amount`);
    }

    const activationError = errors[ACTIVATION_ID];
    const errorId = `${ACTIVATION_ID}-error`;

    return (
        <FormShell {...shell} onCancel={onCancel} onDelete={onDelete}>
            <TextField
                id="gc-number"
                label="Gift card number"
                required
                format="digits"
                maxLength={24}
                autoFocus
                value={draft.gift_card_number}
                onChange={(value) => setField("gift_card_number", value)}
                error={errors["gc-number"]}
            />

            <fieldset className="repeat-section">
                <legend>
                    History<span aria-hidden="true"> *</span>
                </legend>
                {activationError && (
                    <p id={errorId} className="form-field__error">
                        {activationError}
                    </p>
                )}

                {/* Labels the left column once; each radio is also named "Activation, row N". */}
                {draft.history.length > 0 && (
                    <div className="history-row history-row--header" aria-hidden="true">
                        <span className="history-row__activation">Activation</span>
                    </div>
                )}

                {draft.history.map((row, index) => {
                    const id = `history-${row.key}`;
                    const radioId = index === 0 ? ACTIVATION_ID : `${id}-activation`;
                    const typeId = `${id}-type`;
                    return (
                        <div key={row.key} className="repeat-row history-row">
                            {/* The radio has its own fixed column, so it never moves the fields beside it. */}
                            <div className="history-row__activation">
                                <input
                                    id={radioId}
                                    type="radio"
                                    name="gc-activation-row"
                                    checked={row.activation}
                                    aria-label={`Activation, row ${index + 1}`}
                                    aria-describedby={index === 0 && activationError ? errorId : undefined}
                                    onChange={() => markActivation(row.key)}
                                />
                            </div>
                            <div className="history-row__fields">
                                <div className="form-field">
                                    <label htmlFor={typeId}>Row {index + 1} type</label>
                                    <select
                                        id={typeId}
                                        className="form-field__input"
                                        value={row.type}
                                        onChange={(event) => changeType(row.key, event.target.value as HistoryRowType)}
                                    >
                                        {HISTORY_ROW_TYPES.map((type) => (
                                            <option key={type} value={type}>
                                                {HISTORY_ROW_TYPE_LABELS[type]}
                                            </option>
                                        ))}
                                    </select>
                                </div>
                                <TextField
                                    id={`${id}-number`}
                                    label={row.type === "transaction" ? "Transaction number" : "Order number"}
                                    required
                                    format="digits"
                                    maxLength={8}
                                    value={row.number}
                                    onChange={(value) => updateHistoryRow(row.key, { number: value })}
                                    error={errors[`${id}-number`]}
                                />
                                <TextField
                                    id={`${id}-date`}
                                    label="Date"
                                    required
                                    placeholder="MM-DD-YYYY"
                                    format="date"
                                    maxLength={10}
                                    value={row.date}
                                    onChange={(value) => updateHistoryRow(row.key, { date: value })}
                                    error={errors[`${id}-date`]}
                                />
                                <TextField
                                    id={`${id}-time`}
                                    label="Time"
                                    required
                                    placeholder="HHMM"
                                    format="time"
                                    maxLength={4}
                                    value={row.time}
                                    onChange={(value) => updateHistoryRow(row.key, { time: value })}
                                    error={errors[`${id}-time`]}
                                />
                                <TextField
                                    id={`${id}-store`}
                                    label="Store number"
                                    format="digits"
                                    maxLength={3}
                                    value={row.store_number}
                                    onChange={(value) => updateHistoryRow(row.key, { store_number: value })}
                                    error={errors[`${id}-store`]}
                                />
                                <TextField
                                    id={`${id}-amount`}
                                    label="Amount"
                                    placeholder="$0.00"
                                    format="signed-money"
                                    hint="+ added to card, − spent from card"
                                    value={row.amount}
                                    onChange={(value) => updateHistoryRow(row.key, { amount: value })}
                                    error={errors[`${id}-amount`]}
                                />
                                {/* Removing the marked row leaves no row marked; nothing is marked for the user. */}
                                <button
                                    type="button"
                                    className="button button--secondary repeat-row__remove"
                                    aria-label={`Remove history row ${index + 1}`}
                                    onClick={() =>
                                        setField(
                                            "history",
                                            draft.history.filter((r) => r.key !== row.key),
                                        )
                                    }
                                >
                                    ×
                                </button>
                            </div>
                        </div>
                    );
                })}
                <div className="repeat-section__footer">
                    <button
                        id={draft.history.length === 0 ? ACTIVATION_ID : ADD_ROW_ID}
                        type="button"
                        className="button button--secondary"
                        aria-describedby={draft.history.length === 0 && activationError ? errorId : undefined}
                        onClick={() => setField("history", [...draft.history, emptyHistoryRow()])}
                    >
                        + Add history row
                    </button>
                </div>
            </fieldset>

            <ImportantField
                checked={draft.important}
                onChange={(value) => setField("important", value)}
                disabled={prefill !== undefined}
            />

            <TextField
                id="notes"
                label="Notes"
                multiline
                value={draft.notes}
                onChange={(value) => setField("notes", value)}
                error={errors["notes"]}
            />
        </FormShell>
    );
}
