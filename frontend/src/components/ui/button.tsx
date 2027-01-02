import Link from 'next/link';
import type { AnchorHTMLAttributes, ButtonHTMLAttributes } from 'react';

export type ButtonVariant = 'primary' | 'secondary' | 'danger' | 'ghost' | 'whatsapp' | 'sun';

/** The shared button shape, for links that must look like buttons. */
export function buttonClass(variant: ButtonVariant = 'primary', className = ''): string {
  return `rk-btn rk-btn-${variant} ${className}`.trim();
}

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  loading?: boolean;
}

/** 48 px minimum touch target (design tokens). */
export function Button({ variant = 'primary', loading, disabled, className = '', children, ...rest }: ButtonProps) {
  return (
    <button {...rest} disabled={disabled || loading} aria-busy={loading || undefined} className={buttonClass(variant, `w-full ${className}`)}>
      {children}
    </button>
  );
}

export function ButtonLink({ href, variant = 'primary', className = '', ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string; variant?: ButtonVariant }) {
  return <Link {...rest} href={href} className={buttonClass(variant, className)} />;
}
