import type { ReactNode } from 'react';

const tone = {
  error: 'border-danger bg-red-50 text-danger',
  success: 'border-success bg-leaf-50 text-leaf-900',
  info: 'border-info bg-blue-50 text-gray-900',
} as const;

export function Alert({ kind = 'info', children }: { kind?: keyof typeof tone; children: ReactNode }) {
  return (
    <div role={kind === 'error' ? 'alert' : 'status'} className={`rounded-2xl border px-4 py-3 text-sm ${tone[kind]}`}>
      {children}
    </div>
  );
}
