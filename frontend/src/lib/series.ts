/** Sum day-aligned series (same 14-day calendar) into one. */
export function sumPoints(
  series: { date: string; count: number }[][],
): { date: string; count: number }[] {
  const first = series.find((s) => s.length)
  if (!first) return []
  return first.map((p, i) => ({
    date: p.date,
    count: series.reduce((n, s) => n + (s[i]?.count ?? 0), 0),
  }))
}
