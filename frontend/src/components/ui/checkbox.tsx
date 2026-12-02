import { useId, type InputHTMLAttributes, type ReactNode } from 'react';

export interface CheckboxProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'id' | 'type'> {
  label: ReactNode;
  description?: string;
}

export function Checkbox({ label, description, className = '', ...input }: CheckboxProps) {
  const id = useId();
  return (
    <div className={`flex min-h-12 items-start gap-3 ${className}`}>
      <input
        {...input}
        id={id}
        type="checkbox"
        aria-describedby={description ? `${id}-d` : undefined}
        className="mt-1 size-5 shrink-0 accent-teal-600"
      />
      <label htmlFor={id} className="text-base text-gray-900">
        {label}
        {description ? (
          <span id={`${id}-d`} className="block text-sm text-gray-600">
            {description}
          </span>
        ) : null}
      </label>
    </div>
  );
}
