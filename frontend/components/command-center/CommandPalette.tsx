'use client';

import React, { useEffect, useState } from 'react';
import styles from './CommandPalette.module.css';

type Command = {
  id: string;
  label: string;
  description: string;
  prompt: string;
};

const COMMANDS: Command[] = [
  { id: 'lead', label: '/newlead', description: 'Create a new lead draft', prompt: 'Create a new lead with name: [name], email: [email], phone: [phone]' },
  { id: 'task', label: '/task', description: 'Add a new task', prompt: 'Add a task to: [action] by [time]' },
  { id: 'schedule', label: '/schedule', description: 'Propose appointment slots', prompt: 'Propose 3 slots for a [showing/meeting] with this lead' },
  { id: 'sms', label: '/sms', description: 'Draft an SMS', prompt: 'Draft a quick SMS to the lead about [topic]' },
  { id: 'email', label: '/email', description: 'Draft an email', prompt: 'Draft a professional follow-up email regarding [topic]' },
  { id: 'summarize', label: '/summarize', description: 'Summarize lead intelligence', prompt: 'Give me a deep summary of this lead and their current status' },
  { id: 'workflow', label: '/workflow', description: 'Start a specific automation', prompt: 'Start the [Speed-to-Lead/Nurture] workflow for this lead' },
];

export default function CommandPalette({ 
  onSelect, 
  onClose,
  selectedIndex: externalSelectedIndex
}: { 
  onSelect: (prompt: string) => void; 
  onClose: () => void;
  selectedIndex?: number;
}) {
  const [selectedIndex, setSelectedIndex] = useState(externalSelectedIndex || 0);

  useEffect(() => {
    if (externalSelectedIndex !== undefined) {
      setSelectedIndex(externalSelectedIndex);
    }
  }, [externalSelectedIndex]);

  return (
    <div className={styles.palette}>
      <ul className={styles.commandList}>
        {COMMANDS.map((cmd, i) => (
          <li 
            key={cmd.id} 
            className={`${styles.commandItem} ${i === selectedIndex ? styles.commandItemActive : ''}`}
            onClick={() => onSelect(cmd.prompt)}
          >
            <div className={styles.commandInfo}>
              <span className={styles.commandLabel}>{cmd.label}</span>
              <span className={styles.commandDesc}>{cmd.description}</span>
            </div>
            <span className={styles.shortcut}>Enter</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export { COMMANDS };
