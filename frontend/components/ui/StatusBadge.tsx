'use client';

import React, { ReactNode } from 'react';
import Tag from './Tag';

export interface StatusBadgeProps {
  children?: ReactNode;
  variant?: 'default' | 'success' | 'warning' | 'danger' | 'neutral' | 'info';
}

const variantMap = {
  default: 'default',
  success: 'primary',
  warning: 'active',
  danger: 'secondary',
  neutral: 'muted',
  info: 'secondary',
} as const;

export default function StatusBadge({ children, variant = 'default' }: StatusBadgeProps) {
  return <Tag variant={variantMap[variant]} size="sm">{children}</Tag>;
}

export const statusVariants = {};
export const statusSizes = {};
