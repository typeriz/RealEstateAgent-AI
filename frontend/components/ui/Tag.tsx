'use client';

import React, { CSSProperties, ReactNode, forwardRef } from 'react';

export interface TagProps {
  children?: ReactNode;
  variant?: 'default' | 'active' | 'muted' | 'primary' | 'secondary' | 'ghost';
  size?: 'sm' | 'md' | 'lg';
  onClick?: () => void;
  className?: string;
  style?: CSSProperties;
}

const sizeStyles: Record<NonNullable<TagProps['size']>, CSSProperties> = {
  sm: { padding: '4px 10px', fontSize: 12 },
  md: { padding: '6px 12px', fontSize: 13 },
  lg: { padding: '8px 14px', fontSize: 14 },
};

const variantStyles: Record<NonNullable<TagProps['variant']>, CSSProperties> = {
  default: { background: 'var(--surface)', color: 'var(--text-primary)', border: '1px solid var(--border)' },
  active: { background: 'var(--accent-soft)', color: '#fff3e8', border: '1px solid rgba(249,115,22,0.28)' },
  muted: { background: 'rgba(148,163,184,0.14)', color: '#cbd5e1', border: '1px solid rgba(148,163,184,0.16)' },
  primary: { background: 'rgba(250,204,21,0.16)', color: '#fef3c7', border: '1px solid rgba(250,204,21,0.24)' },
  secondary: { background: 'rgba(255,255,255,0.08)', color: 'var(--text-primary)', border: '1px solid var(--border)' },
  ghost: { background: 'transparent', color: 'var(--text-secondary)', border: '1px solid transparent' },
};

const Tag = forwardRef<HTMLDivElement, TagProps>(({ children, variant = 'default', size = 'md', onClick, className, style }, ref) => (
  <div
    ref={ref}
    className={className}
    onClick={onClick}
    style={{
      display: 'inline-flex',
      alignItems: 'center',
      borderRadius: 999,
      fontWeight: 600,
      lineHeight: 1,
      cursor: onClick ? 'pointer' : 'default',
      ...sizeStyles[size],
      ...variantStyles[variant],
      ...style,
    }}
  >
    {children}
  </div>
));

Tag.displayName = 'Tag';

export const tagVariants = variantStyles;
export const tagSizes = sizeStyles;
export default Tag;
