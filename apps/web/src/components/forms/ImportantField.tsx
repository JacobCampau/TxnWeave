// The "Important" checkbox above Notes on every form (D32, UI-27). It is saved with the form's
// Save like any other field. Incomplete documents can't be marked until they are saved.
interface ImportantFieldProps {
    checked: boolean;
    onChange: (checked: boolean) => void;
    disabled: boolean; // true on an incomplete (placeholder) document
}

export default function ImportantField({ checked, onChange, disabled }: ImportantFieldProps) {
    return (
        <div className="form-field">
            <label className="checkbox-field">
                <input
                    id="important"
                    type="checkbox"
                    checked={checked}
                    disabled={disabled}
                    aria-describedby={disabled ? "important-hint" : undefined}
                    onChange={(event) => onChange(event.target.checked)}
                />
                Important
            </label>
            {disabled && (
                <p id="important-hint" className="form-field__hint">
                    Save this document to mark it important
                </p>
            )}
        </div>
    );
}
