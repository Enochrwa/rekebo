/** A path shown as stitches: `done` of `total` are sewn. The words beside it carry the meaning, so
 *  the stitches are decoration to a screen reader unless a label is given. */
export function Journey({ done, total, label }: { done: number; total: number; label?: string }) {
  return (
    <ol className="rk-stitches" {...(label ? { role: 'img', 'aria-label': label } : { 'aria-hidden': true })}>
      {Array.from({ length: total }, (_, i) => <li key={i} data-sewn={i < done} />)}
    </ol>
  );
}
