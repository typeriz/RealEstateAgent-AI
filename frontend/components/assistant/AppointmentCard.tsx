import React, { useState } from 'react';

import { getClientLocale } from '@/lib/locale';
import type { AssistantActionCard } from '@/types/dashboard';

import styles from './AppointmentCard.module.css';

interface AppointmentCardProps {
  action: AssistantActionCard;
  onConfirmProposal: (action: AssistantActionCard, slotIndex: number) => void;
}

type SlotRecord = {
  start?: string;
  end?: string;
};

type EventRecord = {
  appointment_type?: string;
  lead_name?: string;
  starts_at?: string;
  location?: string;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

function readString(value: unknown, fallback = ''): string {
  return typeof value === 'string' && value.trim() ? value : fallback;
}

function readSlots(payload: Record<string, unknown>): SlotRecord[] {
  const { slots } = payload;
  if (!Array.isArray(slots)) return [];
  return slots.filter(isRecord).map((slot) => ({
    start: readString(slot.start),
    end: readString(slot.end),
  }));
}

function readEvent(payload: Record<string, unknown>): EventRecord {
  if (!isRecord(payload.event)) return {};
  return {
    appointment_type: readString(payload.event.appointment_type),
    lead_name: readString(payload.event.lead_name),
    starts_at: readString(payload.event.starts_at),
    location: readString(payload.event.location),
  };
}

function formatDateTime(value: string, dateOptions: Intl.DateTimeFormatOptions, timeOptions?: Intl.DateTimeFormatOptions) {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return null;
  }
  const locale = getClientLocale();

  const dateLabel = parsed.toLocaleDateString(locale, dateOptions);
  if (!timeOptions) {
    return dateLabel;
  }
  return `${dateLabel} at ${parsed.toLocaleTimeString(locale, timeOptions)}`;
}

function formatDuration(start: string, end: string) {
  const startDate = new Date(start);
  const endDate = new Date(end);
  if (Number.isNaN(startDate.getTime()) || Number.isNaN(endDate.getTime())) {
    return 'Time unavailable';
  }
  return `${Math.round((endDate.getTime() - startDate.getTime()) / 60000)} min`;
}

export const AppointmentCard: React.FC<AppointmentCardProps> = ({ action, onConfirmProposal }) => {
  const isProposal = action.tool_name === 'proposeAppointmentSlots';
  const isConfirmation = action.tool_name === 'confirmAppointment';
  const payload = isRecord(action.result_payload) ? action.result_payload : {};
  const [selectedSlot, setSelectedSlot] = useState<number | null>(null);

  if (isProposal) {
    const slots = readSlots(payload);
    const leadName = readString(payload.lead_name, 'the lead');

    return (
      <div className={styles.container}>
        <div className={styles.header}>
          <span className={styles.icon} aria-hidden="true">CAL</span>
          <div className={styles.headerText}>
            <div className={styles.title}>Proposed Slots</div>
            <div className={styles.subtitle}>Select a time to confirm with {leadName}</div>
          </div>
        </div>

        <div className={styles.slotList}>
          {slots.map((slot, index) => {
            const slotLabel = slot.start
              ? formatDateTime(
                  slot.start,
                  { weekday: 'short', month: 'short', day: 'numeric' },
                  { hour: 'numeric', minute: '2-digit' },
                ) ?? 'Time unavailable'
              : 'Time unavailable';

            return (
              <button
                key={`${slot.start || 'slot'}-${index}`}
                type="button"
                className={`${styles.slotItem} ${selectedSlot === index ? styles.selected : ''}`}
                onClick={() => setSelectedSlot(index)}
              >
                <div className={styles.slotTime}>{slotLabel}</div>
                <div className={styles.slotDuration}>{formatDuration(slot.start || '', slot.end || '')}</div>
              </button>
            );
          })}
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
    const event = readEvent(payload);
    const eventLabel = event.starts_at
      ? formatDateTime(
          event.starts_at,
          { weekday: 'long', month: 'long', day: 'numeric' },
          { hour: 'numeric', minute: '2-digit' },
        )
      : null;

    return (
      <div className={`${styles.container} ${styles.confirmed}`}>
        <div className={styles.header}>
          <span className={styles.icon} aria-hidden="true">OK</span>
          <div className={styles.headerText}>
            <div className={styles.title}>Appointment Confirmed</div>
            <div className={styles.subtitle}>
              {readString(event.appointment_type, 'Meeting')} set for {readString(event.lead_name, 'Lead')}
            </div>
          </div>
        </div>

        <div className={styles.details}>
          <div className={styles.detailRow}>
            <span>Time:</span>
            <strong>{eventLabel || 'Schedule pending'}</strong>
          </div>
          {event.location ? (
            <div className={styles.detailRow}>
              <span>Location:</span>
              <strong>{event.location}</strong>
            </div>
          ) : null}
        </div>
      </div>
    );
  }

  return null;
};
