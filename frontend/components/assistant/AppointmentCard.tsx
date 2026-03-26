import React, { useState } from 'react';
import styles from './AppointmentCard.module.css';
import { AssistantActionCard } from '@/types/dashboard';

interface AppointmentCardProps {
  action: AssistantActionCard;
  onConfirmProposal: (action: AssistantActionCard, slotIndex: number) => void;
}

export const AppointmentCard: React.FC<AppointmentCardProps> = ({ action, onConfirmProposal }) => {
  const isProposal = action.tool_name === 'proposeAppointmentSlots';
  const isConfirmation = action.tool_name === 'confirmAppointment';
  const payload = action.result_payload || {};
  
  const [selectedSlot, setSelectedSlot] = useState<number | null>(null);

  if (isProposal) {
    const slots = (payload.slots as any[]) || [];
    const leadName = payload.lead_name || 'the lead';

    return (
      <div className={styles.container}>
        <div className={styles.header}>
          <span className={styles.icon}>📅</span>
          <div className={styles.headerText}>
            <div className={styles.title}>Proposed Slots</div>
            <div className={styles.subtitle}>Select a time to confirm with {leadName}</div>
          </div>
        </div>
        
        <div className={styles.slotList}>
          {slots.map((slot, index) => (
            <button
              key={index}
              type="button"
              className={`${styles.slotItem} ${selectedSlot === index ? styles.selected : ''}`}
              onClick={() => setSelectedSlot(index)}
            >
              <div className={styles.slotTime}>
                {new Date(slot.start).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })} at {new Date(slot.start).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })}
              </div>
              <div className={styles.slotDuration}>
                {Math.round((new Date(slot.end).getTime() - new Date(slot.start).getTime()) / 60000)} min
              </div>
            </button>
          ))}
        </div>

        <div className={styles.footer}>
          <button 
            type="button" 
            className={styles.confirmButton}
            disabled={selectedSlot === null || action.status === 'completed'}
            onClick={() => selectedSlot !== null && onConfirmProposal(action, selectedSlot)}
          >
            {action.status === 'completed' ? 'Confirmed' : 'Confirm Selected Slot'}
          </button>
        </div>
      </div>
    );
  }

  if (isConfirmation) {
    const event = payload.event as any || {};
    return (
      <div className={`${styles.container} ${styles.confirmed}`}>
        <div className={styles.header}>
          <span className={styles.icon}>✅</span>
          <div className={styles.headerText}>
            <div className={styles.title}>Appointment Confirmed</div>
            <div className={styles.subtitle}>{event.appointment_type || 'Meeting'} set for {event.lead_name || 'Lead'}</div>
          </div>
        </div>
        
        <div className={styles.details}>
          <div className={styles.detailRow}>
            <span>Time:</span>
            <strong>
              {new Date(event.starts_at).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' })}
              <br />
              {new Date(event.starts_at).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })}
            </strong>
          </div>
          {event.location && (
            <div className={styles.detailRow}>
              <span>Location:</span>
              <strong>{event.location}</strong>
            </div>
          )}
        </div>
      </div>
    );
  }

  return null;
};
