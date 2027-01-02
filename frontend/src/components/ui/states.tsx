import type { ReactNode } from 'react';
import { Alert } from './alert';
import { Button } from './button';
import { Pattern } from './pattern';

/** An empty screen invites the next step. The horizon is drawn from the title, so each differs. */
export function EmptyState({ title, body, children, seed }: { title: string; body?: ReactNode; children?: ReactNode; seed?: string }) {
  return (
    <div className="rk-empty">
      <Pattern seed={seed ?? title} className="max-w-xs" />
      <p className="rk-section-title">{title}</p>
      {body ? <p className="max-w-sm text-gray-600">{body}</p> : null}
      {children}
    </div>
  );
}

/** Still blocks the shape of what is coming. No pulsing: nothing loops (design rules §6). */
export function LoadingState({ label, rows = 3 }: { label: string; rows?: number }) {
  return (
    <div role="status" aria-busy="true" className="space-y-3">
      {Array.from({ length: rows }, (_, i) => <div key={i} className="rk-skeleton" />)}
      <span className="sr-only">{label}</span>
    </div>
  );
}

export function ErrorState({ message, retryLabel, onRetry }: { message: ReactNode; retryLabel: string; onRetry: () => void }) {
  return (
    <div className="space-y-3">
      <Alert kind="error">{message}</Alert>
      <Button variant="secondary" type="button" onClick={onRetry}>{retryLabel}</Button>
    </div>
  );
}
