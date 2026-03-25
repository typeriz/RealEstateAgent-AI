'use client';

import React, { ButtonHTMLAttributes, ReactNode } from 'react';

export interface IconButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  icon?: ReactNode;
  ariaLabel?: string;
}

export default function IconButton({ icon, children, ariaLabel, style, ...props }: IconButtonProps) {
  return (
    <button
      type="button"
      aria-label={ariaLabel}
      {...props}
      style={{
        width: 38,
        height: 38,
        borderRadius: 14,
        border: '1px solid rgba(255,255,255,0.08)',
        background: 'rgba(255,255,255,0.06)',
        color: '#f8fafc',
        display: 'inline-grid',
        placeItems: 'center',
        cursor: 'pointer',
        ...style,
      }}
    >
      {icon || children}
    </button>
  );
}

export const iconButtonVariants = {};
export const iconButtonSizes = {};
