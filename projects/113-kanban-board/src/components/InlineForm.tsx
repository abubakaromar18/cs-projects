import { useState } from 'react';

interface Props {
  buttonLabel: string;
  inputLabel: string;
  onSubmit: (value: string) => void;
}

/** A button that expands into a one-field form and stays open for repeated entry. */
export function InlineForm({ buttonLabel, inputLabel, onSubmit }: Props) {
  const [value, setValue] = useState<string | null>(null);

  if (value === null) {
    return (
      <button type="button" className="add-column-button" onClick={() => setValue('')}>
        {buttonLabel}
      </button>
    );
  }
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (!value.trim()) return;
        onSubmit(value);
        setValue('');
      }}
      onKeyDown={(event) => event.key === 'Escape' && setValue(null)}
    >
      <input
        aria-label={inputLabel}
        placeholder={inputLabel}
        value={value}
        maxLength={80}
        autoFocus
        onChange={(event) => setValue(event.target.value)}
      />
      <div className="row">
        <button type="submit" className="primary">
          Add
        </button>
        <button type="button" onClick={() => setValue(null)}>
          Cancel
        </button>
      </div>
    </form>
  );
}
