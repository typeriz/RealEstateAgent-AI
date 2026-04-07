import { expect, test } from './fixtures';
import { json, mockAuthenticatedApi } from './api';

test('automation review queue exposes intervention controls and clears after action', async ({ page }) => {
  let reviewQueue = [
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
  ];

  await mockAuthenticatedApi(page, {
    'GET /automation/preferences': () =>
      json({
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
      }),
    'GET /automation/analytics': () => json({ holds: 2, review_queue: reviewQueue.length, auto_sent_today: 0, paused_leads: 1 }),
    'GET /automation/logs?limit=18': () => json([]),
    'GET /automation/worker-status': () =>
      json({ enabled: true, interval_seconds: 300, last_completed_at: '2026-04-03T18:00:00Z', last_error: null }),
    'GET /automation/provider-status': () =>
      json({
        shared_webhook_secret_configured: true,
        facebook_signature_ready: false,
        twilio_signature_ready: false,
        twilio_send_ready: false,
        auto_send_enabled: false,
        docs_path: '/docs/lead-webhook-examples.md',
        endpoints: { website: 'http://localhost:8000/api/leads/webhooks/website' },
        cards: [],
      }),
    'GET /automation/performance': () =>
      json([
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
          review_required_count: reviewQueue.length,
          blocked_reason: 'review_missing_items',
        },
      ]),
    'GET /automation/review-queue': () => json(reviewQueue),
    'GET /leads/sequence-templates': () => json([{ id: 'new-lead-speed-to-lead', name: 'New Lead Speed to Lead' }]),
    'POST /leads/7/followup-drafts/draft-1/review': async () => {
      reviewQueue = [];
      return json({ ok: true });
    },
  });

  await page.goto('/automation', { waitUntil: 'domcontentloaded' });

  await expect(page.getByRole('heading', { name: 'Review queue' })).toBeVisible();
  await expect(page.getByText('Pending because Financing-sensitive language needs review.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Approve' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Discard' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Pause automation' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Mark manual' })).toBeVisible();

  await page.getByRole('button', { name: 'Pause automation' }).click();

  await expect(page.getByText('Lead automation paused.')).toBeVisible();
  await expect(page.getByText('Only blocked or risky messages surface here by default.')).toBeVisible();
});
