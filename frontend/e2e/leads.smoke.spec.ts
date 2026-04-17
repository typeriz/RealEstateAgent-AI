import { expect, test } from './fixtures';
import { json, mockAuthenticatedApi } from './api';

test('leads uses a two-column shell on mid-sized desktop widths to avoid a cramped third rail', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1400, height: 900 });

  await mockAuthenticatedApi(page, {
    'GET /leads': () =>
      json([
        {
          id: 14,
          name: 'QA Agent Lead 004016',
          phone: '510-410-7863',
          email: 'qa.lead@example.com',
          budget: 950000,
          preferences: ['Fremont'],
          stage: 'new',
          heat_score: 'hot',
          notes: 'Needs a same-day response.',
          property_address: '555 Studio Lane',
          source: 'manual',
          last_contacted_at: null,
          next_follow_up_at: '2026-04-17T18:15:00.000Z',
          next_best_action: 'Make first contact with QA Agent Lead 004016 and confirm needs.',
          created_at: '2026-04-17T08:00:00.000Z',
          latest_message_preview: 'Can we see the home this weekend?',
          unread_count: 1,
          reply_needed: false,
          ai_summary: 'Ready for a fast showing follow-up.',
          tags: ['New'],
          score_details: { value: 10 },
        },
      ]),
    'GET /leads/14': () =>
      json({
        id: 14,
        name: 'QA Agent Lead 004016',
        phone: '510-410-7863',
        email: 'qa.lead@example.com',
        budget: 950000,
        preferences: ['Fremont'],
        stage: 'new',
        heat_score: 'hot',
        notes: 'Needs a same-day response.',
        property_address: '555 Studio Lane',
        source: 'manual',
        last_contacted_at: null,
        next_follow_up_at: '2026-04-17T18:15:00.000Z',
        next_best_action: 'Make first contact with QA Agent Lead 004016 and confirm needs.',
        created_at: '2026-04-17T08:00:00.000Z',
        latest_message_preview: 'Can we see the home this weekend?',
        unread_count: 1,
        reply_needed: false,
        ai_summary: 'Ready for a fast showing follow-up.',
        tags: ['New'],
        score_details: { value: 10 },
        latest_reply: null,
        qualification_summary: {
          budget: 950000,
          timeline: '30 days',
          financing_status: 'Pre-approved',
          motivation: 'Move soon',
        },
        next_best_actions: [
          {
            title: 'Confirm timeline, budget, and location',
            reason: 'Qualification details are still incomplete.',
            priority: 'high',
            kind: 'reply',
          },
        ],
        follow_up_sequence: {
          template: 'Fast follow-up',
          template_id: 'template-1',
          mode: 'review_before_send',
          status: 'active',
          current_step: 'First response',
          current_step_index: 0,
          scheduled_for: '2026-04-17T18:15:00.000Z',
          touchpoints: ['Intro', 'Tour'],
          pause_on_reply: true,
          default_channel: 'email',
          default_tone: 'professional',
          execution_status: 'pending',
          last_executed_at: null,
          review_required: false,
          unanswered_outbound_count: 0,
        },
        appointment_intent: {
          ready: true,
          confidence: 'high',
          recommended_type: 'showing',
          suggested_message: 'Offer two touring windows.',
        },
        conversation_messages: [
          {
            id: 'msg-1',
            author_label: 'QA Agent Lead 004016',
            channel: 'email',
            direction: 'inbound',
            created_at: '2026-04-17T08:30:00.000Z',
            content: 'Can we see the home this weekend?',
            metadata: {},
          },
        ],
        interactions: [],
        crm_notes: [],
        recommendations: [],
        followup_drafts: [],
      }),
    'GET /proactive/recommendations?surface=leads&entity_type=lead&entity_id=14&limit=4': () =>
      json([]),
    'GET /leads/intake/sources': () =>
      json([{ id: 'manual', label: 'Manual entry', description: '' }]),
    'GET /leads/sequence-templates': () =>
      json([
        {
          id: 'template-1',
          name: 'Fast follow-up',
          description: 'Default speed-to-lead sequence',
          default_channel: 'email',
          default_tone: 'professional',
          pause_on_reply: true,
          steps: [],
          stages: [{ label: 'First response', delay_hours: 0 }],
        },
      ]),
    'GET /integrations/sms': () =>
      json({ selected_provider: 'twilio' }),
  });

  await page.goto('/leads?lead=14', { waitUntil: 'domcontentloaded' });

  await expect(page.getByRole('heading', { name: 'Lead inbox' })).toBeVisible();

  const gridTemplateColumns = await page.getByTestId('leads-shell').evaluate((element) =>
    window.getComputedStyle(element).gridTemplateColumns,
  );

  expect(gridTemplateColumns.trim().split(/\s+/)).toHaveLength(2);
});
