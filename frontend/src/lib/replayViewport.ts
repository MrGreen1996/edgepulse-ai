export function replayEntryIndex(candles: Array<{ time_unix: number }>, entryUnix: number | null): number {
  if (!candles.length) return 0;
  if (entryUnix === null) return Math.min(candles.length - 1, 20);
  let index = 0;
  for (let i = 0; i < candles.length && candles[i].time_unix <= entryUnix; i++) index = i;
  return index;
}

export function replayContextRange(entryIndex: number, lastIndex: number, visibleBars: number) {
  const capacity = Math.max(5, Math.floor(visibleBars));
  const extraBackBars = Math.max(1, Math.round(capacity * 0.20));
  const to = Math.max(0, Math.min(Math.max(0, lastIndex), entryIndex));
  const from = Math.max(0, to - capacity + 1 - extraBackBars);
  return { from, to };
}
