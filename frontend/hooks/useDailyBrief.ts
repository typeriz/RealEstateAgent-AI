'use client';

import { useCallback, useEffect, useState } from 'react';
import { fetchJson } from '@/lib/api';

export type IntelligenceItem = {
  id: string;
  type: 'reply' | 'task' | 'appointment' | 'doc' | 'workflow' | 'crm' | 'pipeline' | 'deal' | 'lead' | 'calendar' | 'mail';
  title: string;
  urgency: 'low' | 'medium' | 'high' | 'critical';
  description: string;
  action_route?: string | null;
  action_prompt?: string | null;
  tool_name?: string | null;
  tool_arguments?: Record<string, any> | null;
  priority_score?: number;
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

export function useDailyBrief(sessionId?: string | null, enabled = true) {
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

  const preparePriorityAction = useCallback(async (priorityId: string) => {
    if (!sessionId) return null;
    return fetchJson<any>(`/assistant/sessions/${sessionId}/priorities/${priorityId}/prepare`, {
      method: 'POST',
    });
  }, [sessionId]);

  const prepareBulkActions = useCallback(async (priorityIds: string[]) => {
    if (!sessionId || priorityIds.length === 0) return null;
    return fetchJson<any[]>(`/assistant/sessions/${sessionId}/bulk-prepare-priorities`, {
      method: 'POST',
      body: JSON.stringify({ priority_ids: priorityIds }),
    });
  }, [sessionId]);

  useEffect(() => {
    if (!enabled) return;
    refresh();
  }, [enabled, refresh]);

  return { brief, loading, error, refresh, preparePriorityAction, prepareBulkActions };
}
