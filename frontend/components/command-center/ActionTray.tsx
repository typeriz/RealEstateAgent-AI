'use client';

import React from 'react';
import styles from './ActionTray.module.css';

type TrayAction = {
  id: string;
  label: string;
  prompt: string;
};

export default function ActionTray({ 
  actions = [], 
  onSelect 
}: { 
  actions?: TrayAction[]; 
  onSelect: (prompt: string) => void 
}) {
  const defaultActions: TrayAction[] = [
    { id: 'summarize', label: 'Summarize', prompt: 'Summarize our conversation' },
    { id: 'next_steps', label: 'Next Steps', prompt: 'What are our next steps?' },
  ];

  const displayActions = actions.length > 0 ? actions : defaultActions;

  return (
    <div className={styles.tray}>
      {displayActions.map((action) => (
        <button key={action.id} className={styles.actionBtn} onClick={() => onSelect(action.prompt)}>
          {action.label}
        </button>
      ))}
    </div>
  );
}
