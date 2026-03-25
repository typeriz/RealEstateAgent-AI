'use client';

import React, { ReactNode } from 'react';
import Tag from './Tag';

export interface FilterPillProps {
  children: ReactNode;
  checked?: boolean;
  onClick?: () => void;
}

export default function FilterPill({ children, checked, onClick }: FilterPillProps) {
  return (
    <Tag variant={checked ? 'active' : 'default'} size="sm" onClick={onClick}>
      {children}
    </Tag>
  );
}
