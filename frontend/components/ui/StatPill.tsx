'use client';

import React, { ReactNode } from 'react';
import Tag from './Tag';

export interface StatPillProps {
  children: ReactNode;
}

export default function StatPill({ children }: StatPillProps) {
  return <Tag variant="muted" size="md">{children}</Tag>;
}
