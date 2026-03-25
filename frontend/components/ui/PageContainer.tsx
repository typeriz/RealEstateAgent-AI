'use client';

import React, { CSSProperties, ReactNode } from 'react';

export interface PageContainerProps {
  children: ReactNode;
  style?: CSSProperties;
}

export default function PageContainer({ children, style }: PageContainerProps) {
  return (
    <div style={{ width: 'min(1220px, 100%)', margin: '0 auto', ...style }}>
      {children}
    </div>
  );
}
