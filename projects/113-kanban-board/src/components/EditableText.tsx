import { useState } from 'react';

interface Props {
  value: string;
  label: string;
  onChange: (value: string) => void;
}

/** Text that turns into an input when clicked. Enter or blur saves, Escape reverts. */
export function EditableText({ value, label, onChange }: Props) {
  const [draft, setDraft] = useState<string | null>(null);

  if (draft === null) {
    return (
      <button type="button" className="editable" title="Click to rename" onClick={() => setDraft(value)}>
        {value}
      </button>
    );
  }
  return (
    <input
      className="editable"
      aria-label={label}
      value={draft}
      maxLength={80}
      autoFocus
      onFocus={(event) => event.target.select()}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={() => {
        onChange(draft);
        setDraft(null);
      }}
      onKeyDown={(event) => {
        if (event.key === 'Enter') event.currentTarget.blur();
        if (event.key === 'Escape') setDraft(null);
      }}
    />
  );
}
