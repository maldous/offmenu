// Accept a decimal, an ordinary fraction, or a mixed number. Unknown yield
// and zero denominators never become scaling factors.
export function portionAmount(input) {
  const value = String(input).trim();
  const fraction = /^(?:(\d+)\s+)?(\d+)\s*\/\s*(\d+)$/.exec(value);
  const amount = fraction ? Number(fraction[1] || 0) + Number(fraction[2]) / Number(fraction[3])
    : /^\d*\.?\d+$/.test(value) ? Number(value) : NaN;
  return Number.isFinite(amount) && amount > 0 ? amount : null;
}
