'use client';

import React, { ReactNode } from 'react';
import GlassCard from './GlassCard';

export interface ChartCardProps {
  children: ReactNode;
  title?: string;
  subtitle?: string;
}

export default function ChartCard({ children, title, subtitle }: ChartCardProps) {
  return (
    <GlassCard>
      {title ? <h3 style={{ margin: 0 }}>{title}</h3> : null}
      {subtitle ? <p style={{ margin: '6px 0 16px', color: 'rgba(255,255,255,0.64)' }}>{subtitle}</p> : null}
      {children}
    </GlassCard>
  );
}
