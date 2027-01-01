/** How a value is known (ADR-0031). The ONLY way the web shows a truth label. No hooks, so it
 *  also works on the public pages that ship no JavaScript. The line style says how we know; the
 *  words are always there. */
export type TruthKind = 'measured' | 'inspected' | 'reported' | 'manufacturer' | 'estimated';

export function TruthLabel({ kind, label }: { kind: TruthKind; label: string }) {
  return (
    <span data-truth={kind} className={`rk-truth rk-truth-${kind}`}>
      {label}
    </span>
  );
}
