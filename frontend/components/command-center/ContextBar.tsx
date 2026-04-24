'use client';

import React from 'react';
import { motion } from 'framer-motion';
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
    <motion.div
      className={styles.bar}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ type: 'spring', stiffness: 320, damping: 28, mass: 0.82 }}
    >
      <span className={styles.label}>Active Context:</span>
      {pills.map((pill, index) => {
        const sharedProps = {
          className: `${styles.pill} ${pill.active ? styles.pillActive : ''}`,
          initial: { opacity: 0, y: 8 },
          animate: { opacity: 1, y: 0 },
          transition: { type: 'spring', stiffness: 320, damping: 28, mass: 0.82, delay: index * 0.02 },
        } as const;

        const content = (
          <>
            {pill.type === 'mode' && <div className={styles.modeIcon} />}
            {pill.type === 'status' && <div className={styles.statusIcon} />}
            <span>{pill.label}: {pill.value}</span>
          </>
        );

        return onPillClick ? (
          <motion.button
            key={pill.id}
            {...sharedProps}
            type="button"
            onClick={() => onPillClick(pill.id)}
            whileTap={{ scale: 0.985 }}
          >
            {content}
          </motion.button>
        ) : (
          <motion.div key={pill.id} {...sharedProps}>
            {content}
          </motion.div>
        );
      })}
    </motion.div>
  );
}
