'use client';

import React, { CSSProperties, ReactNode, forwardRef } from 'react';

export interface GlassCardProps {
  children: ReactNode;
  className?: string;
  style?: CSSProperties;
  padding?: number | string;
  onClick?: () => void;
}

const GlassCard = forwardRef<HTMLDivElement, GlassCardProps>(
  ({ children, className, style, padding = 24, onClick }, ref) => (
    <div
      ref={ref}
      className={className}
      onClick={onClick}
      style={{
        borderRadius: 'var(--radius-xl)',
        border: '1px solid var(--border)',
        background: 'var(--surface)',
        backdropFilter: 'blur(18px)',
        WebkitBackdropFilter: 'blur(18px)',
        boxShadow: 'var(--shadow-soft)',
        padding,
        ...style,
      }}
    >
      {children}
    </div>
  )
);

GlassCard.displayName = 'GlassCard';

export const cardVariants = {};
export const cardSizes = {};
export default GlassCard;
