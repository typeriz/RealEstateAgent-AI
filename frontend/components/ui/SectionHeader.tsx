'use client';

import React, { ReactNode } from 'react';

export interface SectionHeaderProps {
  title?: string;
  subtitle?: string;
  actions?: ReactNode;
}

export default function SectionHeader({ title, subtitle, actions }: SectionHeaderProps) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 16 }}>
      <div>
        {title ? <h3 style={{ margin: 0, letterSpacing: '-0.04em' }}>{title}</h3> : null}
        {subtitle ? <p style={{ margin: '6px 0 0', color: 'var(--text-secondary)' }}>{subtitle}</p> : null}
      </div>
      {actions}
    </div>
  );
}
