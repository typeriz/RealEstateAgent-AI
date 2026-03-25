'use client';

import React, { ButtonHTMLAttributes, ReactNode } from 'react';

export interface GradientButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  children: ReactNode;
  variant?: 'primary' | 'secondary' | 'ghost';
}

export default function GradientButton({ children, variant = 'primary', style, ...props }: GradientButtonProps) {
  const backgrounds = {
    primary: 'linear-gradient(135deg, #f59e0b, #f97316)',
    secondary: 'rgba(255,255,255,0.06)',
    ghost: 'transparent',
  } as const;

  return (
    <button
      {...props}
      style={{
        border: '1px solid var(--border)',
        borderRadius: 'var(--radius-xl)',
        minHeight: 44,
        padding: '0 18px',
        background: backgrounds[variant],
        color: 'var(--text-primary)',
        fontWeight: 700,
        cursor: 'pointer',
        ...style,
      }}
    >
      {children}
    </button>
  );
}

export const gradientConfig = {};
export const buttonSizes = {};
