'use client';

import React from 'react';
import styles from './ContextBar.module.css';

type ContextPill = {
  id: string;
  label: string;
  value: string;
  active?: boolean;
  type?: 'lead' | 'mode' | 'status';
};

export default function ContextBar({ 
  pills, 
  onPillClick 
}: { 
  pills: ContextPill[]; 
  onPillClick?: (id: string) => void 
}) {
  if (!pills.length) return null;

  return (
    <div className={styles.bar}>
      <span className={styles.label}>Active Context:</span>
      {pills.map((pill) => (
        <div 
          key={pill.id} 
          className={`${styles.pill} ${pill.active ? styles.pillActive : ''}`}
          onClick={() => onPillClick?.(pill.id)}
        >
          {pill.type === 'mode' && <div className={styles.modeIcon} />}
          {pill.type === 'status' && <div className={styles.statusIcon} />}
          <span>{pill.label}: {pill.value}</span>
        </div>
      ))}
    </div>
  );
}
