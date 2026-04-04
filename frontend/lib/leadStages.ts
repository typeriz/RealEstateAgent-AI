import type { LeadStage } from '@/types/dashboard';

export const LEAD_STAGE_OPTIONS: LeadStage[] = [
  'new',
  'contacted',
  'qualified',
  'nurturing',
  'appointment_set',
  'active_buyer',
  'active_seller',
  'touring',
  'offer',
  'closed',
  'lost',
];

export function formatLeadStage(stage: string | null | undefined) {
  if (!stage) return 'Unknown';
  return stage.replace(/_/g, ' ').replace(/\b\w/g, (character) => character.toUpperCase());
}
