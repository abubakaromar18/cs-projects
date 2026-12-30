/**
 * A rough password-strength estimate, used only to warn the user.
 *
 * The estimate starts from the naive "pool size ^ length" entropy, then
 * subtracts for patterns that real crackers try first: common passwords,
 * repeated characters and keyboard/alphabet runs. It is intentionally
 * conservative and is not a substitute for a real estimator like zxcvbn.
 */

export type StrengthLabel = "very weak" | "weak" | "fair" | "strong" | "very strong";

export interface StrengthResult {
  /** Estimated entropy in bits. */
  bits: number;
  label: StrengthLabel;
  /** 0–4, handy for a meter. */
  score: 0 | 1 | 2 | 3 | 4;
  warnings: string[];
}

const COMMON = new Set([
  "password", "123456", "12345678", "123456789", "qwerty", "abc123", "letmein", "iloveyou",
  "admin", "welcome", "monkey", "dragon", "football", "baseball", "sunshine", "princess",
  "password1", "qwertyuiop", "111111", "000000", "trustno1", "passw0rd",
]);

const SEQUENCES = ["abcdefghijklmnopqrstuvwxyz", "qwertyuiopasdfghjklzxcvbnm", "01234567890"];

function poolSize(pw: string): number {
  let pool = 0;
  if (/[a-z]/.test(pw)) pool += 26;
  if (/[A-Z]/.test(pw)) pool += 26;
  if (/[0-9]/.test(pw)) pool += 10;
  if (/[^A-Za-z0-9]/.test(pw)) pool += 33;
  return pool;
}

/** Count characters that continue an ascending run (abc, 123, qwe). */
function sequentialChars(pw: string): number {
  const lower = pw.toLowerCase();
  let count = 0;
  for (let i = 2; i < lower.length; i++) {
    const tri = lower.slice(i - 2, i + 1);
    if (SEQUENCES.some((s) => s.includes(tri))) count++;
  }
  return count;
}

/** Count characters that repeat the one before them. */
function repeatedChars(pw: string): number {
  let count = 0;
  for (let i = 1; i < pw.length; i++) if (pw[i] === pw[i - 1]) count++;
  return count;
}

export function estimateStrength(password: string): StrengthResult {
  const warnings: string[] = [];
  const chars = [...password]; // count code points, not UTF-16 units
  if (chars.length === 0) return { bits: 0, label: "very weak", score: 0, warnings: ["Enter a password"] };

  const perChar = Math.log2(Math.max(poolSize(password), 1));
  let effective = chars.length;

  const lowered = password.toLowerCase().replace(/[0-9!@#$%^&*]+$/, "");
  if (COMMON.has(password.toLowerCase()) || COMMON.has(lowered)) {
    warnings.push("This is one of the most common passwords");
    return { bits: Math.min(10, perChar * 2), label: "very weak", score: 0, warnings };
  }
  const rep = repeatedChars(password);
  if (rep > 0) {
    effective -= rep * 0.75;
    if (rep >= 2) warnings.push("Avoid repeated characters");
  }
  const seq = sequentialChars(password);
  if (seq > 0) {
    effective -= seq * 0.75;
    warnings.push("Avoid sequences like abc, 123 or qwerty");
  }
  if (chars.length < 12) warnings.push("Use at least 12 characters");

  const bits = Math.max(0, Math.round(effective * perChar));
  const score = bits < 28 ? 0 : bits < 40 ? 1 : bits < 60 ? 2 : bits < 80 ? 3 : 4;
  const labels: StrengthLabel[] = ["very weak", "weak", "fair", "strong", "very strong"];
  return { bits, label: labels[score]!, score, warnings };
}
