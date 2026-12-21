/** Run `fn` once the first screen has had a chance to draw (S10-04). Returns a cancel function. */
export function afterFirstPaint(fn: () => void, delayMs = 300): () => void {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const frame = requestAnimationFrame(() => { timer = setTimeout(fn, delayMs); });
  return () => { cancelAnimationFrame(frame); if (timer) clearTimeout(timer); };
}
