'use client';

import React from 'react';
import { formatDateOnlyValue, formatDateValue } from '@/lib/dates';
import styles from './ResultCards.module.css';

type CardProps = {
  title: string;
  status?: string;
  onAction?: (action: string) => void;
  children: React.ReactNode;
  actions?: Array<{ label: string; onClick?: () => void; href?: string; variant?: 'primary' | 'secondary'; disabled?: boolean }>;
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
            <button key={i} onClick={action.onClick} disabled={action.disabled} className={action.variant === 'primary' ? styles.primaryBtn : styles.secondaryBtn}>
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
      <div className={styles.field}><span className={styles.fieldLabel}>Due</span><span className={styles.fieldValue}>{formatDateOnlyValue(dueDate) || 'No date'}</span></div>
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
      <div className={styles.field}><span className={styles.fieldLabel}>Time</span><span className={styles.fieldValue}>{formatDateValue(time) || 'No time'}</span></div>
      <div className={styles.field}><span className={styles.fieldLabel}>Type</span><span className={styles.fieldValue}>{type}</span></div>
      {location && <div className={styles.field}><span className={styles.fieldLabel}>Location</span><span className={styles.fieldValue}>{location}</span></div>}
    </div>
  </BaseCard>
);

export const DraftCard = ({
  type,
  subject,
  body,
  status,
  onEdit,
  onSend,
  onApprove,
  editLabel,
  sendLabel,
  sendDisabled,
}: {
  type: 'Email' | 'SMS';
  subject?: string;
  body: string;
  status?: string;
  onEdit: () => void;
  onSend: () => void;
  onApprove: () => void;
  editLabel?: string;
  sendLabel?: string;
  sendDisabled?: boolean;
}) => {
  const completed = status === 'completed';

  return (
    <BaseCard
      title={subject || (type === 'SMS' ? 'Text Message' : 'New Email')}
      type={completed ? `Sent ${type}` : `Draft ${type}`}
      typeClass={completed ? styles.sentCard : styles.draftCard}
      status={status}
      actions={
        completed
          ? [
              { label: editLabel || 'Open', onClick: onEdit, variant: 'secondary' },
              { label: sendLabel || 'Sent', onClick: onApprove, variant: 'primary', disabled: true },
            ]
          : [
              { label: editLabel || 'Edit', onClick: onEdit, variant: 'secondary' },
              { label: sendLabel || 'Send', onClick: onSend, variant: 'primary', disabled: sendDisabled },
            ]
      }
    >
      <div className={styles.draftBody}>{body}</div>
    </BaseCard>
  );
};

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

type DownloadCardAction = {
  label: string;
  prompt: string;
};

type DownloadReviewCardProps = {
  name: string;
  category: string;
  sourceLabel?: string;
  summary: string;
  highlights?: string[];
  excerpt?: string | null;
  csvPreview?: { headers: string[]; rows: string[][] } | null;
  previewKind?: string | null;
  onOpen: () => void;
  onAttach?: () => void;
  onPromptSelect?: (prompt: string) => void;
  suggestedPrompts?: DownloadCardAction[];
  unavailable?: boolean;
};

export const DownloadReviewCard = ({
  name,
  category,
  sourceLabel,
  summary,
  highlights = [],
  excerpt,
  csvPreview,
  previewKind,
  onOpen,
  onAttach,
  onPromptSelect,
  suggestedPrompts = [],
  unavailable = false,
}: DownloadReviewCardProps) => (
  <BaseCard
    title={name}
    type={unavailable ? 'Download Unavailable' : 'Download Review'}
    typeClass={unavailable ? styles.downloadUnavailableCard : styles.downloadReviewCard}
    actions={[
      { label: 'Open in Downloads', onClick: onOpen, variant: 'primary' },
      ...(onAttach ? [{ label: 'Attach to Email', onClick: onAttach, variant: 'secondary' as const }] : []),
    ]}
  >
    <div className={styles.fieldGroup}>
      <div className={styles.field}><span className={styles.fieldLabel}>Type</span><span className={styles.fieldValue}>{category}</span></div>
      {sourceLabel ? <div className={styles.field}><span className={styles.fieldLabel}>Source</span><span className={styles.fieldValue}>{sourceLabel}</span></div> : null}
      {previewKind ? <div className={styles.field}><span className={styles.fieldLabel}>Preview</span><span className={styles.fieldValue}>{previewKind}</span></div> : null}
    </div>
    <div className={styles.downloadSummary}>{summary}</div>
    {highlights.length ? (
      <div className={styles.downloadHighlightList}>
        {highlights.slice(0, 5).map((item) => (
          <div key={item} className={styles.downloadHighlight}>{item}</div>
        ))}
      </div>
    ) : null}
    {csvPreview?.headers?.length ? (
      <div className={styles.downloadTableWrap}>
        <table className={styles.downloadTable}>
          <thead>
            <tr>
              {csvPreview.headers.map((header) => <th key={header}>{header}</th>)}
            </tr>
          </thead>
          <tbody>
            {csvPreview.rows.map((row, rowIndex) => (
              <tr key={`row-${rowIndex}`}>
                {csvPreview.headers.map((header, cellIndex) => <td key={`${header}-${rowIndex}`}>{row[cellIndex] || ''}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    ) : excerpt ? (
      <pre className={styles.downloadExcerpt}>{excerpt}</pre>
    ) : null}
    {suggestedPrompts.length && onPromptSelect ? (
      <div className={styles.downloadActionRow}>
        {suggestedPrompts.slice(0, 2).map((item) => (
          <button key={item.prompt} type="button" className={styles.secondaryBtn} onClick={() => onPromptSelect(item.prompt)}>
            {item.label}
          </button>
        ))}
      </div>
    ) : null}
  </BaseCard>
);

type DownloadMatchChooserCardProps = {
  query: string;
  candidates: Array<{
    id: string;
    filename: string;
    category: string;
    source_label: string;
    created_at?: string | null;
    use_prompt: string;
  }>;
  onChoose?: (prompt: string) => void;
  onOpen?: (downloadId: string) => void;
};

export const DownloadMatchChooserCard = ({ query, candidates, onChoose, onOpen }: DownloadMatchChooserCardProps) => (
  <BaseCard
    title="Choose a file"
    type="Download Matches"
    typeClass={styles.downloadReviewCard}
  >
    <div className={styles.downloadSummary}>I found multiple managed downloads for "{query}". Pick the file you want me to inspect.</div>
    <div className={styles.downloadCandidateList}>
      {candidates.map((candidate) => (
        <div key={candidate.id} className={styles.downloadCandidate}>
          <div className={styles.downloadCandidateMeta}>
            <strong>{candidate.filename}</strong>
            <span>{candidate.category}</span>
            <span>{candidate.source_label}</span>
          </div>
          <div className={styles.downloadActionRow}>
            {onChoose ? (
              <button type="button" className={styles.primaryBtn} onClick={() => onChoose(candidate.use_prompt)}>
                Use This File
              </button>
            ) : null}
            {onOpen ? (
              <button type="button" className={styles.secondaryBtn} onClick={() => onOpen(candidate.id)}>
                Open in Downloads
              </button>
            ) : null}
          </div>
        </div>
      ))}
    </div>
  </BaseCard>
);

type PageReviewCardProps = {
  pageTitle: string;
  routeLabel?: string;
  focus?: string | null;
  summary: string;
  sections?: Array<{ title: string; summary: string }>;
  findings?: string[];
  nextSteps?: string[];
  onOpen?: () => void;
  onPromptSelect?: (prompt: string) => void;
  suggestedPrompts?: DownloadCardAction[];
};

export const PageReviewCard = ({
  pageTitle,
  routeLabel,
  focus,
  summary,
  sections = [],
  findings = [],
  nextSteps = [],
  onOpen,
  onPromptSelect,
  suggestedPrompts = [],
}: PageReviewCardProps) => (
  <BaseCard
    title={pageTitle}
    type="Page Review"
    typeClass={styles.pageReviewCard}
    actions={onOpen ? [{ label: 'Open page', onClick: onOpen, variant: 'secondary' }] : undefined}
  >
    <div className={styles.fieldGroup}>
      {routeLabel ? <div className={styles.field}><span className={styles.fieldLabel}>Route</span><span className={styles.fieldValue}>{routeLabel}</span></div> : null}
      {focus ? <div className={styles.field}><span className={styles.fieldLabel}>Focus</span><span className={styles.fieldValue}>{focus}</span></div> : null}
    </div>
    <div className={styles.pageReviewSummary}>{summary}</div>
    {sections.length ? (
      <div className={styles.pageSectionList}>
        {sections.slice(0, 4).map((section) => (
          <div key={`${section.title}-${section.summary}`} className={styles.pageSection}>
            <strong>{section.title}</strong>
            <span>{section.summary}</span>
          </div>
        ))}
      </div>
    ) : null}
    {findings.length ? (
      <div className={styles.pageBulletGroup}>
        <span className={styles.fieldLabel}>Findings</span>
        <ul className={styles.pageBulletList}>
          {findings.slice(0, 4).map((item) => <li key={item}>{item}</li>)}
        </ul>
      </div>
    ) : null}
    {nextSteps.length ? (
      <div className={styles.pageBulletGroup}>
        <span className={styles.fieldLabel}>Next Steps</span>
        <ul className={styles.pageBulletList}>
          {nextSteps.slice(0, 4).map((item) => <li key={item}>{item}</li>)}
        </ul>
      </div>
    ) : null}
    {suggestedPrompts.length && onPromptSelect ? (
      <div className={styles.downloadActionRow}>
        {suggestedPrompts.slice(0, 3).map((item) => (
          <button key={item.prompt} type="button" className={styles.secondaryBtn} onClick={() => onPromptSelect(item.prompt)}>
            {item.label}
          </button>
        ))}
      </div>
    ) : null}
  </BaseCard>
);
