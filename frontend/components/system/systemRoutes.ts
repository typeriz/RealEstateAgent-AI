import type { AssistantWorkflow } from '@/lib/assistantWorkflow';
import { isAgentMode, isSingleUserMode } from '@/lib/productMode';

export type SystemRouteItem = {
  label: string;
  description: string;
  route: string;
  shortcut?: string;
  meta?: string;
  recordedAt?: number;
  workflow?: AssistantWorkflow;
  assistantPrompt?: string;
};

const baseSystemRoutes: SystemRouteItem[] = [
  { label: 'Assistant', description: 'AI help for leads, mail, and workflow', route: '/command-center', shortcut: 'H' },
  { label: 'Workspace', description: 'Listing workspace', route: '/workspace', shortcut: 'W' },
  { label: 'Today', description: 'Daily priorities and queue', route: '/dashboard', shortcut: 'D' },
  { label: 'Finance', description: 'Mortgage tools and proposal sheets', route: '/finance', shortcut: 'F' },
  { label: 'Calendar', description: 'Schedule, events, and follow-ups', route: '/calendar', shortcut: 'C' },
  { label: 'Mail', description: 'Inbox, drafts, and send flow', route: '/mail', shortcut: 'M' },
  { label: 'Tasks', description: 'Task queue and action management', route: '/tasks', shortcut: 'T' },
  { label: 'Pipeline', description: 'Deal pipeline by stage', route: '/pipeline', shortcut: 'P' },
  { label: 'Leads', description: 'Lead list and contact visibility', route: '/leads', shortcut: 'L' },
  { label: 'Address Book', description: 'Contact directory', route: '/address-book', shortcut: 'B' },
  { label: 'MLS', description: 'Matches and watch workflows', route: '/mls', shortcut: 'S' },
  { label: 'Notifications', description: 'Recommendations and alerts', route: '/notifications' },
  { label: 'Automation', description: 'Automation rules and logs', route: '/automation' },
];

const hideBrokerageRoutes = isAgentMode() || isSingleUserMode();

export const systemRoutes: SystemRouteItem[] = hideBrokerageRoutes
  ? baseSystemRoutes.filter((item) => item.route !== '/automation')
  : baseSystemRoutes;

export const createRouteItems: SystemRouteItem[] = [
  { label: 'New Task', description: 'Create a task from anywhere in the app', route: '/tasks', shortcut: 'T', meta: 'Quick flow', workflow: { type: 'task.create' } },
  { label: 'New Reminder', description: 'Open a reminder task flow', route: '/tasks', shortcut: 'R', meta: 'Quick flow', workflow: { type: 'task.create', priority: 'medium', title: 'Reminder', notes: 'Assistant reminder' } },
  { label: 'Lead Note', description: 'Capture a note and attach it to a lead record', route: '/leads', shortcut: 'N', meta: 'CRM', workflow: { type: 'lead.note', interaction_type: 'note' } },
  { label: 'Lead Text', description: 'Open a quick lead text composer', route: '/leads', shortcut: 'X', meta: 'CRM', workflow: { type: 'lead.message', channel: 'sms' } },
  { label: 'Lead Email', description: 'Open a quick lead email composer', route: '/leads', shortcut: 'E', meta: 'CRM', workflow: { type: 'lead.message', channel: 'email' } },
  { label: 'Schedule Showing', description: 'Open a showing scheduler flow', route: '/calendar', shortcut: 'S', meta: 'Quick flow', workflow: { type: 'calendar.compose', title: 'Showing', description: 'Property showing' } },
  { label: 'New Calendar Event', description: 'Open the event composer', route: '/calendar', shortcut: 'C', meta: 'Quick flow', workflow: { type: 'calendar.compose' } },
  { label: 'New Mail Draft', description: 'Open the mail composer', route: '/mail', shortcut: 'M', meta: 'Quick flow', workflow: { type: 'mail.compose' } },
  { label: 'New Proposal', description: 'Open a proposal composer with finance presets', route: '/finance', shortcut: 'F', meta: 'Finance', workflow: { type: 'proposal.compose', variant: 'buyer', title: 'Client financing proposal', home_price: 825000, down_payment: 82500, annual_rate_percent: 6.625, term_years: 30, fixed30_rate: 6.625, arm5_rate: 5.875, arm7_rate: 6.05, arm10_rate: 6.2 } },
  { label: 'Summarize Lead', description: 'Ask the assistant for a lead summary', route: '/command-center', shortcut: 'R', meta: 'Copilot', assistantPrompt: 'Summarize this lead and tell me what I should do next.' },
  { label: 'Open Assistant', description: 'Start a conversation with the copilot', route: '/command-center', shortcut: 'A', meta: 'Copilot' },
];
