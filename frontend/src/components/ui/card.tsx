import type { ElementType, HTMLAttributes, ReactNode } from 'react';

export interface CardProps extends HTMLAttributes<HTMLElement> {
  as?: ElementType;
  /** Draws the gold corner. Only for shops Rekebo has verified. */
  verified?: boolean;
  strong?: boolean;
  link?: boolean;
  children: ReactNode;
}

export function Card({ as: Tag = 'div', verified, strong, link, className = '', children, ...rest }: CardProps) {
  return (
    <Tag {...rest} className={['rk-card', verified ? 'rk-verified' : '', strong ? 'rk-card-strong' : '', link ? 'rk-card-link' : '', className].filter(Boolean).join(' ')}>
      {children}
    </Tag>
  );
}

export const isVerifiedTier = (tier: string): boolean => tier === 'verified' || tier === 'trusted';
