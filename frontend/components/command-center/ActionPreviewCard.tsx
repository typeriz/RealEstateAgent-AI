'use client';

import React, { useEffect, useState } from 'react';
import styles from './ActionPreview.module.css';
import type { AssistantActionCard } from '@/types/dashboard';

type ActionPreviewProps = {
  action: AssistantActionCard;
  onConfirm: (payload?: any) => void;
  onCancel: () => void | Promise<void>;
  onUpdate: (payload: any) => void | Promise<void>;
};

const getRiskInfo = (toolName: string, executionRisk?: string) => {
  if (executionRisk === 'high') return { label: 'High Risk', class: styles.riskHigh, variant: styles.actionPreviewHigh };
  if (executionRisk === 'medium') return { label: 'Medium', class: styles.riskMedium, variant: styles.actionPreviewMedium };
  if (executionRisk === 'low') return { label: 'Low', class: styles.riskLow, variant: '' };
  const highRisk = ['sendEmail', 'sendSms', 'sendLeadMessage', 'sendProposalEmail'];
  const mediumRisk = ['updateLead', 'assignLeadOwner', 'updateLeadStage', 'updateTask', 'createTask', 'createCalendarEvent'];
  
  if (highRisk.includes(toolName)) return { label: 'High Risk', class: styles.riskHigh, variant: styles.actionPreviewHigh };
  if (mediumRisk.includes(toolName)) return { label: 'Medium', class: styles.riskMedium, variant: styles.actionPreviewMedium };
  return { label: 'Low', class: styles.riskLow, variant: '' };
};

const getActionTypeLabel = (toolName: string) => {
  const labels: Record<string, string> = {
    sendSms: 'Send Text Message',
    sendEmail: 'Send Email',
    sendLeadMessage: 'Send Message',
    updateLead: 'Update Lead Record',
    assignLeadOwner: 'Reassign Owner',
    updateLeadStage: 'Change Lead Stage',
    createTask: 'Create Task',
    updateTask: 'Update Task',
    deleteTask: 'Delete Task',
    createReminder: 'Create Reminder',
    createCalendarEvent: 'Schedule Event',
    updateCalendarEvent: 'Update Event',
    cancelCalendarEvent: 'Cancel Event',
    sendProposalEmail: 'Send Proposal',
    confirmPendingAction: 'Confirm Action',
    cancelPendingAction: 'Discard Draft',
    updatePendingAction: 'Confirm Update',
  };
  return labels[toolName] || 'Action Preview';
};

export const ActionPreviewCard = ({ action, onConfirm, onCancel, onUpdate }: ActionPreviewProps) => {
  const [isEditing, setIsEditing] = useState(false);
  const payload = (action.result_payload?.preview || action.result_payload || {}) as Record<string, any>;
  const [editedPayload, setEditedPayload] = useState<Record<string, any>>(payload);
  const [isSaving, setIsSaving] = useState(false);
  const execution = (action.result_payload?.execution || {}) as { risk?: string; label?: string };
  const risk = getRiskInfo(action.tool_name, execution.risk);

  useEffect(() => {
    setEditedPayload(payload);
  }, [action.id, payload]);

  const handleSave = async () => {
    setIsSaving(true);
    try {
      await Promise.resolve(onUpdate(editedPayload));
      setIsEditing(false);
    } finally {
      setIsSaving(false);
    }
  };

  const isDateTimeField = (key: string) => ['starts_at', 'ends_at', 'due_date'].includes(key);

  const formatDateStr = (str: any) => {
    if (!str || typeof str !== 'string' || !str.includes('T')) return String(str);
    try {
      const d = new Date(str);
      if (isNaN(d.getTime())) return str;
      return d.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
    } catch { return str; }
  };

  const toLocalInputValue = (str: any) => {
    if (!str || typeof str !== 'string' || !str.includes('T')) return String(str || '');
    const d = new Date(str);
    if (isNaN(d.getTime())) return String(str);
    const year = d.getFullYear();
    const month = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    const hours = String(d.getHours()).padStart(2, '0');
    const minutes = String(d.getMinutes()).padStart(2, '0');
    return `${year}-${month}-${day}T${hours}:${minutes}`;
  };

  const fromLocalInputValue = (str: string) => {
    if (!str) return str;
    const d = new Date(str);
    if (isNaN(d.getTime())) return str;
    return d.toISOString();
  };

  const renderDiff = (label: string, oldVal: any, newVal: any) => {
    if (oldVal === newVal || newVal === undefined) return null;
    return (
      <div className={styles.previewField} key={label}>
        <span className={styles.previewLabel}>{label}</span>
        <div className={styles.diffRow}>
          <span className={styles.oldValue}>{formatDateStr(oldVal || 'None')}</span>
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"><line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg>
          <span className={styles.newValue}>{formatDateStr(newVal)}</span>
        </div>
      </div>
    );
  };

  const renderField = (label: string, key: string, multiline = false) => {
    const value = isEditing ? editedPayload[key] : payload[key];
    if (value === undefined && !isEditing) return null;

    return (
      <div className={styles.previewField} key={label}>
        <span className={styles.previewLabel}>{label}</span>
        {isEditing ? (
          multiline ? (
            <textarea 
              className={styles.editableArea} 
              value={String(value || '')} 
              onChange={(e) => setEditedPayload({ ...editedPayload, [key]: e.target.value })}
            />
          ) : (
            <input 
              className={styles.editableInput} 
              type={isDateTimeField(key) ? 'datetime-local' : 'text'} 
              value={isDateTimeField(key) ? toLocalInputValue(value) : String(value || '')} 
              onChange={(e) => setEditedPayload({ ...editedPayload, [key]: isDateTimeField(key) ? fromLocalInputValue(e.target.value) : e.target.value })}
            />
          )
        ) : (
          <span className={styles.previewValue}>{formatDateStr(value)}</span>
        )}
      </div>
    );
  };

  return (
    <div className={`${styles.actionPreview} ${risk.variant}`}>
      <div className={styles.previewHeader}>
        <span className={styles.previewType}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
          {getActionTypeLabel(action.tool_name)}
        </span>
        <span className={`${styles.riskBadge} ${risk.class}`}>{risk.label}</span>
      </div>
      {execution.label ? (
        <div className={styles.previewReason}>
          {execution.label}
        </div>
      ) : null}

      <h4 className={styles.previewTitle}>{action.title}</h4>
      
      {action.description && (
        <div className={styles.previewReason}>
          {action.description}
        </div>
      )}

      <div className={styles.payloadBox}>
        {/* SMS / Email / Message Fields */}
        {(action.tool_name.includes('Message') || action.tool_name.includes('Sms') || action.tool_name.includes('Email')) && (
          <>
            {renderField('Recipient', payload.to_email !== undefined ? 'to_email' : 'lead_reference')}
            {renderField('Subject', 'subject')}
            {renderField('Message Body', 'body', true)}
          </>
        )}

        {/* Task / Reminder Fields */}
        {(action.tool_name.includes('Task') || action.tool_name.includes('Reminder')) && (
          <>
            {renderField('Title', 'title')}
            {renderField('Due Date', 'due_date')}
            {renderField('Priority', 'priority')}
            {renderField('Notes', 'notes', true)}
          </>
        )}

        {/* Calendar Fields */}
        {(action.tool_name.includes('Calendar') || action.tool_name.includes('Appointment')) && (
          <>
            {renderField('Title', 'title')}
            {renderField('Start Time', 'starts_at')}
            {renderField('Location', 'location')}
            {renderField('Description', 'description', true)}
          </>
        )}

        {/* CRM Update Diffing */}
        {action.tool_name === 'updateLead' && (
          <>
            {renderDiff('Stage', payload.old_stage, payload.stage)}
            {renderDiff('Owner', payload.old_owner, payload.owner_name)}
            {renderField('Timeline', 'timeline')}
            {renderField('Budget', 'budget')}
          </>
        )}

        {action.tool_name === 'updateTask' && (
          <>
            {renderDiff('Title', payload.old_title, payload.title)}
            {renderDiff('Due Date', payload.old_due_date, payload.due_date)}
            {renderDiff('Priority', payload.old_priority, payload.priority)}
            {renderField('Notes', 'notes', true)}
          </>
        )}

        {action.tool_name === 'updateCalendarEvent' && (
          <>
            {renderDiff('Title', payload.old_title, payload.title)}
            {renderDiff('Start Time', payload.old_starts_at, payload.starts_at)}
            {renderDiff('Location', payload.old_location, payload.location)}
            {renderField('Description', 'description', true)}
          </>
        )}

        {action.tool_name === 'updatePendingAction' && (
          <>
            {Object.keys(payload.updates || {}).map(k => (
              <div key={k}>{renderField(k.replace(/_/g, ' ').toUpperCase(), `updates.${k}`)}</div>
            ))}
          </>
        )}
        
        {/* Generic fallback fields if nothing matched */}
        {!['Message', 'Sms', 'Email', 'Task', 'Reminder', 'Calendar', 'Appointment', 'updateLead'].some(k => action.tool_name.includes(k)) && (
           Object.keys(payload).filter(k => k !== 'workflow' && k !== 'preview' && k !== 'updates').map(key => renderField(key.replace(/_/g, ' ').toUpperCase(), key))
        )}
      </div>

      <div className={styles.previewActions}>
        {isEditing ? (
          <>
            <button className={styles.cancelBtn} onClick={() => { setEditedPayload(payload); setIsEditing(false); }} disabled={isSaving}>Cancel Edit</button>
            <button className={styles.saveBtn} onClick={() => void handleSave()} disabled={isSaving}>{isSaving ? 'Saving...' : 'Save Changes'}</button>
          </>
        ) : (
          <>
            <button className={styles.cancelBtn} onClick={() => void onCancel()}>Cancel</button>
            <button className={styles.editBtn} onClick={() => setIsEditing(true)}>Edit</button>
            <button className={styles.confirmBtn} onClick={() => onConfirm()}>Confirm & Execute</button>
          </>
        )}
      </div>
    </div>
  );
};
