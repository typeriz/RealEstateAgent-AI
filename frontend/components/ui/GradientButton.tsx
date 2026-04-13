'use client';

import React, { ButtonHTMLAttributes, ReactNode } from 'react';

export interface GradientButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  children: ReactNode;
  variant?: 'primary' | 'secondary' | 'ghost';
}

export default function GradientButton({ children, variant = 'primary', style, ...props }: GradientButtonProps) {
  const backgrounds = {
    primary: 'var(--accent-gradient)',
    secondary: 'var(--button-secondary-bg, var(--surface-2))',
    ghost: 'transparent',
  } as const;

  const borders = {
    primary: 'color-mix(in srgb, var(--accent-solid) 26%, transparent)',
    secondary: 'var(--button-secondary-border, var(--border-1))',
    ghost: 'transparent',
  } as const;

  return (
    <button
      {...props}
      style={{
        border: `1px solid ${borders[variant]}`,
        borderRadius: 'var(--radius-md)',
        minHeight: 46,
        padding: '0 18px',
        background: backgrounds[variant],
        color: variant === 'ghost' ? 'var(--text-2)' : 'var(--text-primary)',
        fontWeight: 700,
        letterSpacing: '-0.01em',
        boxShadow: variant === 'primary' ? '0 16px 34px color-mix(in srgb, var(--accent-solid) 18%, transparent)' : 'none',
        cursor: 'pointer',
        opacity: props.disabled ? 0.6 : 1,
        ...style,
      }}
    >
      {children}
    </button>
  );
}

export const gradientConfig = {};
export const buttonSizes = {};
