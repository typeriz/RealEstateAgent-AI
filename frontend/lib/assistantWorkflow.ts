'use client';

export type AssistantWorkflow =
  | { type: 'mail.draft'; draft_id: string }
  | { type: 'calendar.event'; event_id: string }
  | {
      type: 'lead.note';
      lead_id?: number;
      lead_name?: string;
      lead_email?: string | null;
      lead_phone?: string | null;
      lead_context?: string | null;
      title?: string;
      note?: string;
      interaction_type?: 'note' | 'call' | 'email' | 'tour' | 'offer';
    }
  | {
      type: 'lead.message';
      lead_id?: number;
      lead_name?: string;
      lead_email?: string | null;
      lead_phone?: string | null;
      lead_context?: string | null;
      channel?: 'sms' | 'email';
      subject?: string;
      body?: string;
      preferred_queue?: 'all' | 'reply_needed' | 'hot';
    }
  | {
      type: 'workspace.studio';
      listing_id?: number;
      address?: string;
      city?: string;
      neighborhood?: string;
      price?: number;
      property_type?: string;
      hoa_information?: string;
      tone?: string;
      broker_notes?: string;
      bedrooms?: number;
      bathrooms?: number;
      square_feet?: number;
      lot_size_sqft?: number;
      draft?: {
        headline?: string;
        mls_description?: string;
        zillow_description?: string;
        redfin_description?: string;
        social_version?: string;
        luxury_version?: string;
        features?: string[];
        upgrades?: string[];
        neighborhood_highlights?: string[];
        confidence_summary?: string;
        image_urls?: string[];
        verification_checklist?: string[];
      };
    }
  | {
      type: 'finance.mortgage';
      home_price?: number;
      down_payment?: number;
      annual_rate_percent?: number;
      term_years?: number;
      annual_taxes?: number;
      annual_insurance?: number;
      monthly_pmi?: number;
      monthly_hoa?: number;
      fixed30_rate?: number;
      arm5_rate?: number;
      arm7_rate?: number;
      arm10_rate?: number;
    }
  | {
      type: 'finance.affordability';
      gross_monthly_income?: number;
      monthly_debt_payments?: number;
      proposed_housing_payment?: number;
    }
  | {
      type: 'finance.ltv';
      property_value?: number;
      loan_amount?: number;
    }
  | {
      type: 'finance.closing';
      loan_amount?: number;
      low_percent?: number;
      high_percent?: number;
    }
  | {
      type: 'task.create';
      title?: string;
      due_date?: string;
      priority?: 'low' | 'medium' | 'high';
      related_entity_type?: 'listing' | 'lead' | 'pipeline';
      related_entity_id?: number | null;
      lead_name?: string;
      lead_email?: string | null;
      lead_phone?: string | null;
      lead_context?: string | null;
      notes?: string;
    }
  | { type: 'task.edit'; task_id: number }
  | { type: 'mail.compose'; to_email?: string; subject?: string; body?: string }
  | {
      type: 'proposal.compose';
      client_name?: string;
      to_email?: string;
      title?: string;
      variant?: 'buyer' | 'agent' | 'refinance';
      home_price?: number;
      down_payment?: number;
      annual_rate_percent?: number;
      term_years?: number;
      annual_taxes?: number;
      annual_insurance?: number;
      monthly_pmi?: number;
      monthly_hoa?: number;
      fixed30_rate?: number;
      arm5_rate?: number;
      arm7_rate?: number;
      arm10_rate?: number;
      current_loan_balance?: number;
      current_rate_percent?: number;
      current_term_years?: number;
      current_monthly_payment?: number;
    }
  | {
      type: 'calendar.compose';
      title?: string;
      starts_at?: string;
      ends_at?: string;
      location?: string;
      description?: string;
      lead_name?: string;
      lead_email?: string | null;
      lead_phone?: string | null;
      lead_context?: string | null;
    };

const STORAGE_KEY = 'assistant-workflow';
const EVENT_NAME = 'assistant:workflow';

export function persistAssistantWorkflow(workflow: AssistantWorkflow) {
  if (typeof window === 'undefined') return;
  window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(workflow));
}

export function consumeAssistantWorkflow(): AssistantWorkflow | null {
  if (typeof window === 'undefined') return null;
  const raw = window.sessionStorage.getItem(STORAGE_KEY);
  if (!raw) return null;
  window.sessionStorage.removeItem(STORAGE_KEY);
  try {
    return JSON.parse(raw) as AssistantWorkflow;
  } catch {
    return null;
  }
}

export function dispatchAssistantWorkflow(workflow: AssistantWorkflow, options?: { persist?: boolean }) {
  if (typeof window === 'undefined') return;
  if (options?.persist) {
    window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(workflow));
  }
  window.dispatchEvent(new CustomEvent(EVENT_NAME, { detail: workflow }));
}

export function subscribeAssistantWorkflow(listener: (workflow: AssistantWorkflow) => void) {
  if (typeof window === 'undefined') {
    return () => {};
  }
  const handler = (event: Event) => {
    const customEvent = event as CustomEvent<AssistantWorkflow>;
    if (customEvent.detail) {
      listener(customEvent.detail);
    }
  };
  window.addEventListener(EVENT_NAME, handler as EventListener);
  return () => window.removeEventListener(EVENT_NAME, handler as EventListener);
}
