import { filterDigits, filterMoney, maskDate, padTime } from "../../documents/fieldRules";

// What a field accepts as the user types (D17, D18, documents-page "MaskedInput, MoneyInput,
// DigitsInput"). Other characters are dropped before they reach the form.
//  - digits: ID and number fields
//  - date: MM-DD-YYYY, the dashes are added automatically
//  - time: military time HHMM, no colon; 1 to 3 digits are padded with zeros on blur
//  - money / signed-money: digits, ".", "," and "$"; signed-money also allows a leading "-"
export type FieldFormat = "digits" | "date" | "time" | "money" | "signed-money";

function applyFormat(format: FieldFormat | undefined, raw: string): string {
    switch (format) {
        case "digits":
        case "time":
            return filterDigits(raw);
        case "date":
            return maskDate(raw);
        case "money":
            return filterMoney(raw, false);
        case "signed-money":
            return filterMoney(raw, true);
        default:
            return raw;
    }
}

// The touch keypad for each format. Signed money gets the full keyboard, because the
// number keypads on phones have no minus key.
function inputModeFor(format: FieldFormat | undefined) {
    if (format === "digits" || format === "time" || format === "date") return "numeric";
    if (format === "money") return "decimal";
    return undefined;
}

// One labelled text input (or textarea) with its hint and error message.
// Required fields show "*" (documents-page.md). An input in error gets the error style
// and is linked to its message with aria-describedby (color-system: "Input in error").
// Validation on blur (UI-13) is handled by FormShell for every field at once.
interface TextFieldProps {
    id: string;
    label: string;
    value: string;
    onChange: (value: string) => void;
    error?: string;
    hint?: string;
    required?: boolean;
    maxLength?: number;
    format?: FieldFormat;
    placeholder?: string;
    multiline?: boolean;
    autoFocus?: boolean;
}

export default function TextField({
    id,
    label,
    value,
    onChange,
    error,
    hint,
    required = false,
    maxLength,
    format,
    placeholder,
    multiline = false,
    autoFocus = false,
}: TextFieldProps) {
    const hintId = `${id}-hint`;
    const errorId = `${id}-error`;
    const describedBy = [hint ? hintId : null, error ? errorId : null].filter(Boolean).join(" ");

    const shared = {
        id,
        value,
        placeholder,
        maxLength,
        autoFocus,
        required,
        "aria-invalid": error ? true : undefined,
        "aria-describedby": describedBy || undefined,
        className: error ? "form-field__input form-field__input--error" : "form-field__input",
    };

    // "900" -> "0900". This runs before FormShell's blur check, so the padded value is checked.
    function handleBlur() {
        if (format === "time") {
            const padded = padTime(value);
            if (padded !== value) onChange(padded);
        }
    }

    return (
        <div className="form-field">
            <label htmlFor={id}>
                {label}
                {required && <span aria-hidden="true"> *</span>}
            </label>

            {multiline ? (
                <textarea {...shared} rows={4} onChange={(event) => onChange(event.target.value)} />
            ) : (
                <input
                    {...shared}
                    type="text"
                    autoComplete="off"
                    inputMode={inputModeFor(format)}
                    onChange={(event) => onChange(applyFormat(format, event.target.value))}
                    onBlur={handleBlur}
                />
            )}

            {hint && (
                <p id={hintId} className="form-field__hint">
                    {hint}
                </p>
            )}
            {error && (
                <p id={errorId} className="form-field__error">
                    {error}
                </p>
            )}
        </div>
    );
}
