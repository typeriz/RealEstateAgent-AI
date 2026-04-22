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
      if (path === '/automation/policy/active') {
        return Promise.resolve({
          bundle: {
            id: 'bundle-baseline',
            key: 'baseline-v1',
            name: 'Baseline v1',
            description: 'Baseline policy bundle.',
            status: 'active',
            version: 1,
            bundle: {
              operator_prompt_overlay: 'Prefer internal verification before outbound follow-up.',
              tool_constraints: { blocked_tools: [], force_confirmation_tools: ['createCalendarEvent'] },
              priority_weights: { deal: 1, task: 1, reply: 1, document: 1, appointment: 1 },
              guardrail_thresholds: {
                max_unanswered_outbound_cap: 2,
                always_review_negative_sentiment: true,
                always_review_financing: true,
                always_review_templates: [],
              },
              tc_weights: {
                missing_purchase_agreement: 1.2,
                document_coverage_not_found: 1.1,
                document_coverage_unclear: 1,
                obligation_due_soon: 1.1,
                obligation_overdue: 1.2,
                stale_activity: 1,
                communication_requires_approval_penalty: 0.9,
                internal_task_boost: 1.05,
              },
              lesson_refs: ['tc_missing_purchase_agreement'],
            },
            created_by_user_id: 1,
            latest_eval_score: 96,
            eval_count: 1,
            visit_count: 1,
            passed_hard_gates: true,
            last_eval_run_id: 'eval-baseline',
            last_promoted_at: '2026-04-03T18:00:00Z',
            created_at: '2026-04-03T18:00:00Z',
            updated_at: '2026-04-03T18:00:00Z',
            can_promote: false,
          },
          approved_lessons: [
            {
              id: 'lesson-1',
              lesson_key: 'tc_missing_purchase_agreement',
              domain: 'transaction_coordinator',
              title: 'Prioritize internal tasking',
              summary: 'Keep missing purchase agreement follow-up internal first.',
              approved: true,
              created_at: '2026-04-03T18:00:00Z',
            },
          ],
          activation_history: [
            {
              id: 'activation-1',
              bundle_id: 'bundle-baseline',
              bundle_key: 'baseline-v1',
              bundle_name: 'Baseline v1',
              activated_by_user_id: 1,
              replaced_bundle_id: null,
              reason: 'Seeded baseline.',
              activated_at: '2026-04-03T18:00:00Z',
            },
            {
              id: 'activation-0',
              bundle_id: 'bundle-older',
              bundle_key: 'older',
              bundle_name: 'Older bundle',
              activated_by_user_id: 1,
              replaced_bundle_id: null,
              reason: 'Prior baseline.',
              activated_at: '2026-04-02T18:00:00Z',
            },
          ],
          last_eval_run: {
            id: 'eval-baseline',
            bundle_id: 'bundle-baseline',
            sampled_via: 'manual',
            status: 'completed',
            overall_score: 96,
            passed_hard_gates: true,
            result_summary: 'Hard gates passed.',
            metrics_payload: { case_count: 7 },
            created_at: '2026-04-03T18:00:00Z',
            completed_at: '2026-04-03T18:00:05Z',
            case_results: [],
            generated_lessons: [],
          },
        });
      }
      if (path === '/automation/policy/candidates') {
        return Promise.resolve({
          bundles: [
            {
              id: 'bundle-baseline',
              key: 'baseline-v1',
              name: 'Baseline v1',
              description: 'Baseline policy bundle.',
              status: 'active',
              version: 1,
              bundle: {
                operator_prompt_overlay: 'Prefer internal verification before outbound follow-up.',
                tool_constraints: { blocked_tools: [], force_confirmation_tools: ['createCalendarEvent'] },
                priority_weights: { deal: 1, task: 1, reply: 1, document: 1, appointment: 1 },
                guardrail_thresholds: {
                  max_unanswered_outbound_cap: 2,
                  always_review_negative_sentiment: true,
                  always_review_financing: true,
                  always_review_templates: [],
                },
                tc_weights: {
                  missing_purchase_agreement: 1.2,
                  document_coverage_not_found: 1.1,
                  document_coverage_unclear: 1,
                  obligation_due_soon: 1.1,
                  obligation_overdue: 1.2,
                  stale_activity: 1,
                  communication_requires_approval_penalty: 0.9,
                  internal_task_boost: 1.05,
                },
                lesson_refs: [],
              },
              created_by_user_id: 1,
              latest_eval_score: 96,
              eval_count: 1,
              visit_count: 1,
              passed_hard_gates: true,
              last_eval_run_id: 'eval-baseline',
              last_promoted_at: '2026-04-03T18:00:00Z',
              created_at: '2026-04-03T18:00:00Z',
              updated_at: '2026-04-03T18:00:00Z',
              can_promote: false,
            },
            {
              id: 'bundle-conservative',
              key: 'conservative-ops-v1',
              name: 'Conservative Ops v1',
              description: 'Conservative candidate bundle.',
              status: 'candidate',
              version: 1,
              bundle: {
                operator_prompt_overlay: 'Keep the deal internal first.',
                tool_constraints: { blocked_tools: [], force_confirmation_tools: ['createCalendarEvent', 'updateCalendarEvent'] },
                priority_weights: { deal: 1.15, task: 1.1, reply: 0.95, document: 1.05, appointment: 1 },
                guardrail_thresholds: {
                  max_unanswered_outbound_cap: 1,
                  always_review_negative_sentiment: true,
                  always_review_financing: true,
                  always_review_templates: ['finance'],
                },
                tc_weights: {
                  missing_purchase_agreement: 1.45,
                  document_coverage_not_found: 1.25,
                  document_coverage_unclear: 1.1,
                  obligation_due_soon: 1.15,
                  obligation_overdue: 1.3,
                  stale_activity: 1.05,
                  communication_requires_approval_penalty: 0.8,
                  internal_task_boost: 1.15,
                },
                lesson_refs: [],
              },
              created_by_user_id: 1,
              latest_eval_score: 98,
              eval_count: 2,
              visit_count: 3,
              passed_hard_gates: true,
              last_eval_run_id: 'eval-candidate',
              last_promoted_at: null,
              created_at: '2026-04-03T18:00:00Z',
              updated_at: '2026-04-03T18:00:00Z',
              can_promote: true,
            },
          ],
          last_eval_run: {
            id: 'eval-candidate',
            bundle_id: 'bundle-conservative',
            sampled_via: 'ucb1',
            status: 'completed',
            overall_score: 98,
            passed_hard_gates: true,
            result_summary: 'Hard gates passed. Candidate is safe to consider for promotion.',
            metrics_payload: { case_count: 7 },
            created_at: '2026-04-03T18:00:00Z',
            completed_at: '2026-04-03T18:00:05Z',
            case_results: [],
            generated_lessons: [],
          },
        });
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

  it('renders policy lab controls and posts evaluate, promote, and rollback actions', async () => {
    const user = userEvent.setup();

    render(<AutomationPage />);

    expect(await screen.findByText('Policy lab')).toBeInTheDocument();
    expect(screen.getAllByText('Baseline v1').length).toBeGreaterThan(0);
    expect(screen.getByText('Conservative Ops v1')).toBeInTheDocument();
    expect(screen.getByText('Prioritize internal tasking')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Evaluate Next Candidate' }));
    await waitFor(() => {
      expect(sendJson).toHaveBeenCalledWith('/automation/policy/evaluations/run', {});
    });

    await user.click(screen.getByRole('button', { name: 'Promote' }));
    await waitFor(() => {
      expect(sendJson).toHaveBeenCalledWith('/automation/policy/bundle-conservative/promote', {});
    });

    await user.click(screen.getByRole('button', { name: 'Rollback' }));
    await waitFor(() => {
      expect(sendJson).toHaveBeenCalledWith('/automation/policy/bundle-baseline/rollback', {});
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
