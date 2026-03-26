'use client';

import React from 'react';
import styles from './ResultCards.module.css';

type CardProps = {
  title: string;
  status?: string;
  onAction?: (action: string) => void;
  children: React.ReactNode;
  actions?: Array<{ label: string; onClick?: () => void; href?: string; variant?: 'primary' | 'secondary' }>;
  type: string;
  typeClass: string;
};

const BaseCard = ({ title, status, children, actions, type, typeClass }: CardProps) => (
  <div className={`${styles.card} ${typeClass}`}>
    <div className={styles.cardHeader}>
      <span className={styles.cardType}>{type}</span>
      {status && <span className={`${styles.statusPill} ${status === 'completed' ? styles.statusCompleted : styles.statusPending}`}>{status.replace('_', ' ')}</span>}
    </div>
    <h4 className={styles.cardTitle}>{title}</h4>
    <div className={styles.cardContent}>{children}</div>
    {actions && actions.length > 0 && (
      <div className={styles.cardActions}>
        {actions.map((action, i) => (
          action.href ? (
            <a key={i} href={action.href} className={action.variant === 'primary' ? styles.primaryBtn : styles.secondaryBtn}>
              {action.label}
            </a>
          ) : (
            <button key={i} onClick={action.onClick} className={action.variant === 'primary' ? styles.primaryBtn : styles.secondaryBtn}>
              {action.label}
            </button>
          )
        ))}
      </div>
    )}
  </div>
);

export const LeadCard = ({ name, email, phone, stage, heat, onOpen, onAction }: { name: string; email?: string; phone?: string; stage: string; heat?: number; onOpen: () => void; onAction: (a: string) => void }) => (
  <BaseCard 
    title={name} 
    type="Lead" 
    typeClass={styles.leadCard}
    actions={[
      { label: 'Open Lead', onClick: onOpen, variant: 'primary' },
      { label: 'Schedule', onClick: () => onAction('schedule'), variant: 'secondary' },
      { label: 'SMS', onClick: () => onAction('sms'), variant: 'secondary' }
    ]}
  >
    <div className={styles.fieldGroup}>
      {email && <div className={styles.field}><span className={styles.fieldLabel}>Email</span><span className={styles.fieldValue}>{email}</span></div>}
      {phone && <div className={styles.field}><span className={styles.fieldLabel}>Phone</span><span className={styles.fieldValue}>{phone}</span></div>}
      <div className={styles.field}><span className={styles.fieldLabel}>Stage</span><span className={styles.fieldValue}>{stage.replace('_', ' ')}</span></div>
      {heat !== undefined && <div className={styles.field}><span className={styles.fieldLabel}>Heat</span><span className={styles.fieldValue}>{heat}/100</span></div>}
    </div>
  </BaseCard>
);

export const TaskCard = ({ title, dueDate, priority, status, onComplete, onOpen }: { title: string; dueDate?: string; priority: string; status: string; onComplete: () => void; onOpen: () => void }) => (
  <BaseCard 
    title={title} 
    type="Task" 
    typeClass={styles.taskCard}
    status={status}
    actions={[
      { label: 'Open Task', onClick: onOpen, variant: 'secondary' },
      { label: 'Complete', onClick: onComplete, variant: 'primary' }
    ]}
  >
    <div className={styles.fieldGroup}>
      <div className={styles.field}><span className={styles.fieldLabel}>Due</span><span className={styles.fieldValue}>{dueDate ? new Date(dueDate).toLocaleDateString() : 'No date'}</span></div>
      <div className={styles.field}><span className={styles.fieldLabel}>Priority</span><span className={styles.fieldValue}>{priority}</span></div>
    </div>
  </BaseCard>
);

export const EventCard = ({ title, time, location, type, onReschedule, onOpen }: { title: string; time: string; location?: string; type: string; onReschedule: () => void; onOpen: () => void }) => (
  <BaseCard 
    title={title} 
    type="Event" 
    typeClass={styles.eventCard}
    actions={[
      { label: 'Open Calendar', onClick: onOpen, variant: 'primary' },
      { label: 'Reschedule', onClick: onReschedule, variant: 'secondary' }
    ]}
  >
    <div className={styles.fieldGroup}>
      <div className={styles.field}><span className={styles.fieldLabel}>Time</span><span className={styles.fieldValue}>{new Date(time).toLocaleString()}</span></div>
      <div className={styles.field}><span className={styles.fieldLabel}>Type</span><span className={styles.fieldValue}>{type}</span></div>
      {location && <div className={styles.field}><span className={styles.fieldLabel}>Location</span><span className={styles.fieldValue}>{location}</span></div>}
    </div>
  </BaseCard>
);

export const DraftCard = ({ type, subject, body, onEdit, onSend, onApprove }: { type: 'Email' | 'SMS'; subject?: string; body: string; onEdit: () => void; onSend: () => void; onApprove: () => void }) => (
  <BaseCard 
    title={subject || (type === 'SMS' ? 'Text Message' : 'New Email')} 
    type={`Draft ${type}`} 
    typeClass={styles.draftCard}
    actions={[
      { label: 'Edit', onClick: onEdit, variant: 'secondary' },
      { label: 'Send', onClick: onSend, variant: 'primary' }
    ]}
  >
    <div className={styles.draftBody}>{body}</div>
  </BaseCard>
);

export const DocumentCard = ({ name, type, summary, keyDates, onOpen }: { name: string; type: string; summary: string; keyDates: Array<{ label: string; date: string }>; onOpen: () => void }) => (
  <BaseCard 
    title={name} 
    type="Document" 
    typeClass={styles.draftCard}
    actions={[
      { label: 'Open Doc', onClick: onOpen, variant: 'primary' }
    ]}
  >
    <div className={styles.field}><span className={styles.fieldValue}>{summary}</span></div>
    <div className={styles.fieldGroup}>
      {keyDates.map((kd, i) => (
        <div key={i} className={styles.field}><span className={styles.fieldLabel}>{kd.label}</span><span className={styles.fieldValue}>{kd.date}</span></div>
      ))}
    </div>
  </BaseCard>
);
