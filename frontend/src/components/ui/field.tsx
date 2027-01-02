import { useId, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from 'react';

interface Common {
  label: string;
  hint?: string | undefined;
  error?: string | null | undefined;
}

/** Label, control, then a hint or an error, wired up for screen readers. */
function useDescribed(hint: string | undefined, error: string | null | undefined) {
  const id = useId();
  const describedBy = [hint ? `${id}-hint` : null, error ? `${id}-error` : null].filter(Boolean).join(' ');
  return { id, aria: { 'aria-invalid': error ? true : undefined, 'aria-describedby': describedBy || undefined } };
}

function Messages({ id, hint, error }: { id: string; hint?: string | undefined; error?: string | null | undefined }) {
  if (error) return <p id={`${id}-error`} role="alert" className="rk-error">{error}</p>;
  return hint ? <p id={`${id}-hint`} className="rk-help">{hint}</p> : null;
}

export type FieldProps = Omit<InputHTMLAttributes<HTMLInputElement>, 'id'> & Common & { trailing?: ReactNode };

export function Field({ label, hint, error, trailing, className = '', ...input }: FieldProps) {
  const { id, aria } = useDescribed(hint, error);
  return (
    <div>
      <label htmlFor={id} className="rk-label">{label}</label>
      <div className={trailing ? 'flex gap-2' : undefined}>
        <input {...input} {...aria} id={id} className={`rk-input ${className}`} />
        {trailing}
      </div>
      <Messages id={id} hint={hint} error={error} />
    </div>
  );
}

export function Select({ label, hint, error, className = '', children, ...select }: Omit<SelectHTMLAttributes<HTMLSelectElement>, 'id'> & Common) {
  const { id, aria } = useDescribed(hint, error);
  return (
    <div>
      <label htmlFor={id} className="rk-label">{label}</label>
      <select {...select} {...aria} id={id} className={`rk-input ${className}`}>{children}</select>
      <Messages id={id} hint={hint} error={error} />
    </div>
  );
}

export function TextArea({ label, hint, error, className = '', ...area }: Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, 'id'> & Common) {
  const { id, aria } = useDescribed(hint, error);
  return (
    <div>
      <label htmlFor={id} className="rk-label">{label}</label>
      <textarea {...area} {...aria} id={id} className={`rk-input ${className}`} />
      <Messages id={id} hint={hint} error={error} />
    </div>
  );
}
