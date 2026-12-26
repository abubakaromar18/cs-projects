// Example patterns offered in the "Try an example" menu.
export const PRESETS = [
  {
    label: 'ISO dates',
    pattern: '(?<year>\\d{4})-(?<month>0[1-9]|1[0-2])-(?<day>\\d{2})',
    flags: 'g',
    text: 'Released 2024-03-15, patched 2024-11-02; not a date: 2024-13-40.',
    replacement: '$<day>/$<month>/$<year>',
  },
  {
    label: 'Email addresses',
    pattern: '([\\w.+-]+)@([\\w-]+(?:\\.[\\w-]+)+)',
    flags: 'gi',
    text: 'Contact ada@example.com or grace.hopper+navy@mail.example.org.',
    replacement: '<$1 at $2>',
  },
  {
    label: 'Repeated words',
    pattern: '\\b(\\w+)\\s+\\1\\b',
    flags: 'gi',
    text: 'This is is a test of the the back-reference feature.',
    replacement: '$1',
  },
  {
    label: 'Prices (lookbehind)',
    pattern: '(?<=\\$)\\d+(?:\\.\\d{2})?',
    flags: 'g',
    text: 'Coffee $3.50, bagel $2, tip 15%, total $5.50.',
    replacement: '[$&]',
  },
  {
    label: 'Log lines',
    pattern: '^\\[(\\w+)\\]\\s+(.*)$',
    flags: 'gm',
    text: '[INFO] server started\n[WARN] disk 91% full\n[ERROR] connection refused',
    replacement: '$1: $2',
  },
  {
    label: 'Catastrophic backtracking',
    pattern: '^(a+)+$',
    flags: '',
    text: 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa!',
    replacement: '',
  },
];
