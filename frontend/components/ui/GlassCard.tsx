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
        borderRadius: 'var(--radius-lg)',
        border: '1px solid var(--border-subtle, var(--border))',
        background: 'var(--surface-panel-strong, var(--surface-panel, var(--surface)))',
        boxShadow: 'var(--shadow-card)',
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
