const SIGNIFICANT_FIGURES = 4

// toPrecision only turns exponential below 1e-6, and -0.00007009 is too wide for a column
export function significant(value: number): string {
  if (value !== 0 && Math.abs(value) < 1e-3) return value.toExponential(SIGNIFICANT_FIGURES - 1)
  return value.toPrecision(SIGNIFICANT_FIGURES)
}
