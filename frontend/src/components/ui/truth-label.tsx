/** How a value is known (ADR-0031). The ONLY way the web shows a truth label. No hooks, so it
 *  also works on the public pages that ship no JavaScript. Colours carry no meaning alone: the
 *  words are always there. */
export type TruthKind = 'measured' | 'inspected' | 'reported' | 'manufacturer' | 'estimated';

const tone: Record<TruthKind, string> = {
  measured: 'bg-teal-50 text-teal-900',
  inspected: 'bg-leaf-50 text-leaf-900',
  reported: 'bg-gray-100 text-gray-800',
  manufacturer: 'bg-blue-50 text-gray-900',
  estimated: 'bg-amber-100 text-gray-900',
};

export function TruthLabel({ kind, label }: { kind: TruthKind; label: string }) {
  return (
    <span data-truth={kind} className={`inline-block rounded-full px-2 py-0.5 text-xs font-semibold ${tone[kind]}`}>
      {label}
    </span>
  );
}
