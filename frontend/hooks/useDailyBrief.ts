'use client';

import { useCallback, useEffect, useState } from 'react';
import { fetchJson } from '@/lib/api';

export type IntelligenceItem = {
  id: string;
  type: 'lead' | 'task' | 'calendar' | 'document' | 'pipeline' | 'mail';
  label: string;
  urgency: 'low' | 'medium' | 'high' | 'critical';
  reason: string;
  action_route?: string | null;
  action_prompt?: string | null;
};

export type DailyBrief = {
  summary: string;
  hot_leads_count: number;
  overdue_tasks_count: number;
  upcoming_events_count: number;
  deals_at_risk_count: number;
  unread_messages_count: number;
  pending_documents_count: number;
  priority_items: IntelligenceItem[];
  generated_at: string;
};

export function useDailyBrief() {
  const [brief, setBrief] = useState<DailyBrief | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchJson<DailyBrief>('/assistant/daily-brief');
      setBrief(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load intelligence brief.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  return { brief, loading, error, refresh };
}
