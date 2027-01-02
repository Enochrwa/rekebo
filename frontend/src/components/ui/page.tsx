import type { ReactNode } from 'react';

/** The page frame and its one heading. */
export function Page({ children, className = '', ...rest }: { children: ReactNode; className?: string }) {
  return <main {...rest} className={`rk-page ${className}`}>{children}</main>;
}

export function PageHeader({ title, lead, action }: { title: ReactNode; lead?: ReactNode; action?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0 flex-1">
        <h1 className="rk-title">{title}</h1>
        {lead ? <p className="rk-lead">{lead}</p> : null}
      </div>
      {action}
    </header>
  );
}
