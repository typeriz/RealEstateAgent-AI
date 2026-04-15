import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import AutomationPage from './page';

let mockAgentMode = false;
let mockSingleUserMode = true;
const fetchJson = jest.fn();
const sendJson = jest.fn();
const updateJson = jest.fn();
const notifyError = jest.fn();
const notifySuccess = jest.fn();

jest.mock('@/lib/api', () => ({
  fetchJson: (...args: unknown[]) => fetchJson(...args),
  sendJson: (...args: unknown[]) => sendJson(...args),
  updateJson: (...args: unknown[]) => updateJson(...args),
}));

jest.mock('@/hooks/useToastStack', () => ({
  useToastStack: () => ({
    toasts: [],
    dismissToast: jest.fn(),
    notifyError,
    notifySuccess,
  }),
}));

jest.mock('@/components/ui/ToastStack', () => function ToastStack() {
  return null;
});

jest.mock('@/lib/productMode', () => ({
  isAgentMode: () => mockAgentMode,
  isSingleUserMode: () => mockSingleUserMode,
}));

describe('AutomationPage', () => {
  beforeEach(() => {
    mockAgentMode = false;
    mockSingleUserMode = false;
    fetchJson.mockReset();
    sendJson.mockReset();
    updateJson.mockReset();
    notifyError.mockReset();
    notifySuccess.mockReset();

    sendJson.mockResolvedValue({ ok: true });

    fetchJson.mockImplementation((path: string) => {
      if (path === '/automation/preferences') {
        return Promise.resolve({
          automation_mode: 'review_before_send',
          quiet_hours_enabled: true,
          quiet_hours_start: '21:00',
          quiet_hours_end: '07:00',
          escalation_delay_hours: 24,
          sla_enabled: true,
          recurring_task_generation_enabled: true,
          allow_weekend_automation: true,
          automation_aggressiveness: 'balanced',
          safe_auto_send_enabled: false,
          max_unanswered_outbound: 2,
          human_review_on_financing: true,
          human_review_on_negative_sentiment: true,
          stage_sla_hours: { new: 4, contacted: 24, touring: 12, offer: 8, pending: 24 },
          updated_at: '2026-04-03T18:00:00Z',
        });
      }
      if (path === '/automation/analytics') {
        return Promise.resolve({ holds: 2, review_queue: 1, auto_sent_today: 0, paused_leads: 1 });
      }
      if (path === '/automation/logs?limit=18') {
        return Promise.resolve([]);
      }
      if (path === '/automation/worker-status') {
        return Promise.resolve({ enabled: true, interval_seconds: 300, last_completed_at: '2026-04-03T18:00:00Z', last_error: null });
      }
      if (path === '/automation/provider-status') {
        return Promise.resolve({
          shared_webhook_secret_configured: true,
          facebook_signature_ready: false,
          twilio_signature_ready: false,
          twilio_send_ready: false,
          auto_send_enabled: false,
          docs_path: '/docs/lead-webhook-examples.md',
          endpoints: { website: 'http://localhost:8000/api/leads/webhooks/website' },
          cards: [],
        });
      }
      if (path === '/automation/performance') {
        return Promise.resolve([
          {
            lead_id: 7,
            lead_name: 'Jamie Buyer',
            source: 'website',
            current_sequence_stage: 'new',
            sequence_template_id: 'new-lead-speed-to-lead',
            sequence_template_name: 'New Lead Speed to Lead',
            automation_enabled: true,
            total_messages_attempted: 2,
            total_messages_sent: 1,
            total_delivery_failures: 0,
            reply_detected: false,
            sequence_completed: false,
            sequence_paused: false,
            last_automation_run_at: '2026-04-03T18:00:00Z',
            next_scheduled_run_at: '2026-04-03T19:00:00Z',
            last_outcome_summary: 'Queued for review.',
            appointment_booked: false,
            performance_status: 'Active',
            response_rate: 50,
            conversion_ready: false,
            high_engagement: false,
            action_path: '/leads/7',
            automation_mode: 'review_before_send',
            automation_mode_override: null,
            review_required_count: 1,
            blocked_reason: 'review_missing_items',
          },
        ]);
      }
      if (path === '/automation/review-queue') {
        return Promise.resolve([
          {
            lead_id: 7,
            lead_name: 'Jamie Buyer',
            draft_id: 'draft-1',
            channel: 'email',
            body_preview: 'Hi Jamie, I can outline lender options and next steps.',
            created_at: '2026-04-03T18:05:00Z',
            sequence_step: 'Initial follow-up',
            template: 'Speed to lead',
            review_reason: 'Financing-sensitive language needs review.',
            safety_decision: 'review_required',
            action_path: '/leads/7',
          },
        ]);
      }
      if (path === '/leads/sequence-templates') {
        return Promise.resolve([{ id: 'new-lead-speed-to-lead', name: 'New Lead Speed to Lead' }]);
      }
      return Promise.reject(new Error(`Unexpected fetch: ${path}`));
    });
  });

  it('shows the full intervention set for review queue items', async () => {
    const user = userEvent.setup();

    render(<AutomationPage />);

    expect(await screen.findByText('Pending because Financing-sensitive language needs review.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Pause automation' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Mark manual' })).toBeInTheDocument();
    expect(screen.getByText('Blocked: Review Missing Items')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Pause automation' }));

    await waitFor(() => {
      expect(sendJson).toHaveBeenCalledWith('/leads/7/followup-drafts/draft-1/review', {
        action: 'pause_automation',
        provider: undefined,
      });
    });
  });

  it('renders an agent-mode placeholder instead of bootstrapping broker automation APIs', () => {
    mockAgentMode = true;
    mockSingleUserMode = false;

    render(<AutomationPage />);

    expect(screen.getByText('Automation controls are on the way')).toBeInTheDocument();
    expect(screen.getByText(/Right now the product is focused on agent mode/i)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Go to Today' })).toHaveAttribute('href', '/dashboard');
    expect(fetchJson).not.toHaveBeenCalled();
  });

  it('renders a single-user unavailable state before any automation APIs boot', () => {
    mockAgentMode = false;
    mockSingleUserMode = true;

    render(<AutomationPage />);

    expect(screen.getByRole('heading', { name: 'Automation workspace unavailable' })).toBeInTheDocument();
    expect(screen.getByText(/single-user mode/i)).toBeInTheDocument();
    expect(fetchJson).not.toHaveBeenCalled();
  });
});
