import { expect, test, type Page } from './fixtures';
import { json, mockAuthenticatedApi } from './api';

async function expectPaletteToOpenAndRestore(page: Page) {
  const launcher = page.getByRole('button', { name: 'Open assistant' });
  await launcher.focus();

  await page.keyboard.press('Control+K');
  await expect(page.getByRole('dialog', { name: 'Jump, create, and resume work' })).toBeVisible();
  await expect(
    page.getByPlaceholder('Search routes, flows, pinned records, or recent actions'),
  ).toBeFocused();

  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog', { name: 'Jump, create, and resume work' })).toHaveCount(0);
  await expect(launcher).toBeFocused();
}

test('finance workspace keeps keyboard access to shared command chrome', async ({ page }) => {
  await mockAuthenticatedApi(page, {});

  await page.goto('/finance', { waitUntil: 'domcontentloaded' });

  await expect(page.getByRole('heading', { level: 1, name: 'Finance' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Monthly Payment' })).toBeVisible();
  await expectPaletteToOpenAndRestore(page);
});

test('settings route loads instead of sending operators to a 404', async ({ page }) => {
  await mockAuthenticatedApi(page, {});

  await page.goto('/settings', { waitUntil: 'domcontentloaded' });

  await expect(page.getByRole('heading', { level: 1, name: 'Settings' })).toBeVisible();
  await expect(page.getByRole('heading', { level: 2, name: 'Assistant Runtime' })).toBeVisible();
  await expect(page.getByRole('heading', { level: 2, name: 'Provider Status' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Assistant Settings' })).toHaveAttribute('href', '/command-center');
  await expectPaletteToOpenAndRestore(page);
});

test('dashboard triage keeps queue switching and shared command chrome accessible', async ({ page }) => {
  await mockAuthenticatedApi(page, {
    'GET /dashboard/stats': () =>
      json({
        metrics: {
          active_listings: 2,
          new_leads: 3,
          pending_deals: 1,
          pipeline_value: 4200000,
          tasks_due_today: 1,
        },
        featured_listings: [
          {
            id: 4,
            image: '/listing.jpg',
            price: 1295000,
            address: '123 Ocean View Ave',
            beds: 4,
            baths: 3,
            sqft: 2450,
            status: 'available',
            city: 'Los Angeles',
            neighborhood: 'Westchester',
            views: 112,
            leads: 5,
            revenue: 0,
            description: 'Bright updated home with outdoor entertaining space.',
            property_type: 'Single-family home',
            tags: [],
            insights: [],
          },
        ],
        recent_leads: [],
        hot_leads: [
          {
            id: 9,
            name: 'Amber Farooqui',
            phone: '510-340-8663',
            email: 'amber@example.com',
            budget: 1700000,
            preferences: [],
            stage: 'qualified',
            heat_score: 'hot',
            notes: '',
            property_address: '123 Ocean View Ave',
            source: 'Website',
            last_contacted_at: null,
            next_follow_up_at: null,
            next_best_action: 'Offer two showing windows today.',
            created_at: '2026-03-30T09:00:00.000Z',
            latest_message_preview: 'Interested in touring this week.',
            unread_count: 1,
            reply_needed: true,
            ai_summary: 'Needs a fast showing follow-up.',
            tags: [],
            score_details: { category: 'hot', value: 93, reason: 'Recent inbound engagement.' },
          },
        ],
        due_today_tasks: [
          {
            id: 31,
            title: 'Confirm showing window',
            due_date: '2026-03-31T18:00:00.000Z',
            priority: 'high',
            status: 'open',
            review_state: 'new',
            recurring_rule: 'none',
            related_entity_type: 'lead',
            related_entity_id: 9,
            origin_type: 'assistant',
            origin_title: 'Reply queue',
            notes: 'Offer 2pm or 4pm.',
            created_at: '2026-03-31T09:00:00.000Z',
          },
        ],
        pipeline_items: [],
        at_risk_deals: [
          {
            id: 7,
            title: 'Ocean View escrow',
            stage: 'pending',
            deal_value: 1250000,
            confidence_label: 'watch',
            at_risk: true,
            lead_id: 9,
            listing_id: null,
            client_name: 'Amber Farooqui',
            next_action: 'Call the lender before noon.',
            days_in_stage: 6,
            stage_updated_at: '2026-03-29T09:00:00.000Z',
            created_at: '2026-03-01T09:00:00.000Z',
            recommendations: [],
          },
        ],
        recent_activity: [],
        recommendations: [
          {
            id: 'rec-1',
            title: 'Call the lender before noon',
            reason: 'Escrow needs a financing check-in.',
            priority: 'high',
            related_entity_type: 'deal',
            related_entity_id: 7,
            entity_label: 'Ocean View escrow',
            cta_label: 'Open',
            action_path: '/pipeline',
            source_signals: ['Deal at risk'],
          },
        ],
        notifications: [
          {
            id: 'note-1',
            type: 'system',
            title: 'New buyer interest',
            message: 'A matched buyer opened the listing three times this morning.',
            priority: 'medium',
            created_at: '2026-03-31T16:30:00.000Z',
            read: false,
            action_path: '/leads/9',
          },
        ],
        mls_watch_summaries: [
          {
            id: 'watch-1',
            name: 'Westside buyers',
            route: '/mls',
            watch_status: 'active',
            cache_status: 'fresh',
            result_count: 12,
            high_fit_count: 3,
            top_matches: [],
            filters: {},
          },
        ],
        mls_buyer_matches: [],
        total_listings: 2,
        total_leads: 1,
        total_investments: 0,
        active_listings: 2,
        pending_listings: 0,
        sold_listings: 0,
        total_views: 112,
        estimated_revenue: 0,
        recent_entries: [],
        activity_by_day: [],
        investment_summary: {},
      }),
    'GET /recommendations/history': () =>
      json([
        {
          id: 'rec-history-1',
          title: 'Follow up on seller docs',
          reason: 'Completed from the dashboard queue.',
          updated_at: '2026-03-31T15:00:00.000Z',
        },
      ]),
  });

  await page.goto('/dashboard', { waitUntil: 'domcontentloaded' });

  await expect(page.getByRole('heading', { name: 'Daily triage' })).toBeVisible();
  await expect(page.getByRole('button', { name: /Priorities/i })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByRole('heading', { level: 3, name: 'Call the lender before noon' })).toBeVisible();

  await page.getByRole('button', { name: /Due Today/i }).click();
  await expect(page.getByRole('button', { name: /Due Today/i })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.locator('textarea[name="task-notes-31"]')).toHaveValue('Offer 2pm or 4pm.');

  await expectPaletteToOpenAndRestore(page);
});

test('dashboard mobile layout does not overflow horizontally', async ({ page }) => {
  await mockAuthenticatedApi(page, {
    'GET /dashboard/stats': () =>
      json({
        metrics: {
          active_listings: 2,
          new_leads: 3,
          pending_deals: 1,
          pipeline_value: 2430000,
          tasks_due_today: 4,
        },
        featured_listings: [
          {
            id: 4,
            image: '/listing.jpg',
            price: 1295000,
            address: '123 Ocean View Ave',
            beds: 4,
            baths: 3,
            sqft: 2450,
            status: 'available',
            city: 'Los Angeles',
            neighborhood: 'Westchester',
            views: 112,
            leads: 5,
            revenue: 0,
            description: 'Bright updated home with outdoor entertaining space.',
            property_type: 'Single-family home',
            tags: [],
            insights: [],
          },
        ],
        recent_leads: [],
        hot_leads: [
          {
            id: 9,
            name: 'Amber Farooqui',
            phone: '510-340-8663',
            email: 'amber@example.com',
            budget: 1700000,
            preferences: [],
            stage: 'qualified',
            heat_score: 'hot',
            notes: '',
            property_address: '123 Ocean View Ave',
            source: 'Website',
            last_contacted_at: null,
            next_follow_up_at: null,
            next_best_action: 'Offer two showing windows today.',
            created_at: '2026-03-30T09:00:00.000Z',
            latest_message_preview: 'Interested in touring this week.',
            unread_count: 1,
            reply_needed: true,
            ai_summary: 'Needs a fast showing follow-up.',
            tags: [],
            score_details: { category: 'hot', value: 93, reason: 'Recent inbound engagement.' },
          },
        ],
        due_today_tasks: [
          {
            id: 31,
            title: 'Confirm showing window',
            due_date: '2026-03-31T18:00:00.000Z',
            priority: 'high',
            status: 'open',
            review_state: 'new',
            recurring_rule: 'none',
            related_entity_type: 'lead',
            related_entity_id: 9,
            origin_type: 'assistant',
            origin_title: 'Reply queue',
            notes: 'Offer 2pm or 4pm.',
            created_at: '2026-03-31T09:00:00.000Z',
          },
        ],
        pipeline_items: [],
        at_risk_deals: [
          {
            id: 7,
            title: 'Ocean View escrow',
            stage: 'pending',
            deal_value: 1250000,
            confidence_label: 'watch',
            at_risk: true,
            lead_id: 9,
            listing_id: null,
            client_name: 'Amber Farooqui',
            next_action: 'Call the lender before noon.',
            days_in_stage: 6,
            stage_updated_at: '2026-03-29T09:00:00.000Z',
            created_at: '2026-03-01T09:00:00.000Z',
            recommendations: [],
          },
        ],
        recent_activity: [],
        recommendations: [
          {
            id: 'rec-1',
            title: 'Follow up on financing proposal for 555 Studio Lane is overdue',
            reason: 'This high priority task is overdue by 120 hours. Clear it or move it forward now.',
            priority: 'high',
            related_entity_type: 'deal',
            related_entity_id: 7,
            entity_label: 'Follow up on financing proposal for 555 Studio Lane',
            cta_label: 'Open',
            action_path: '/pipeline',
            source_signals: ['overdue task', 'high'],
          },
        ],
        notifications: [
          {
            id: 'note-1',
            type: 'system',
            title: 'New buyer interest',
            message: 'A matched buyer opened the listing three times this morning.',
            priority: 'medium',
            created_at: '2026-03-31T16:30:00.000Z',
            read: false,
            action_path: '/leads/9',
          },
        ],
        mls_watch_summaries: [
          {
            id: 'watch-1',
            name: 'Westside buyers',
            route: '/mls',
            watch_status: 'active',
            cache_status: 'fresh',
            result_count: 12,
            high_fit_count: 3,
            top_matches: [],
            filters: {},
          },
        ],
        mls_buyer_matches: [],
        total_listings: 2,
        total_leads: 1,
        total_investments: 0,
        active_listings: 2,
        pending_listings: 0,
        sold_listings: 0,
        total_views: 112,
        estimated_revenue: 0,
        recent_entries: [],
        activity_by_day: [],
        investment_summary: {},
      }),
    'GET /recommendations/history': () =>
      json([
        {
          id: 'rec-history-1',
          title: 'Follow up with Proactive Buyer',
          reason: 'No reply has gone out for 0 hours. Keep speed-to-lead momentum.',
          updated_at: '2026-03-31T15:00:00.000Z',
        },
      ]),
  });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/dashboard', { waitUntil: 'domcontentloaded' });

  await expect(page.getByRole('heading', { name: 'Daily triage' })).toBeVisible();

  const layoutMetrics = await page.evaluate(() => ({
    innerWidth: window.innerWidth,
    docScrollWidth: document.documentElement.scrollWidth,
    bodyScrollWidth: document.body.scrollWidth,
  }));

  expect(layoutMetrics.docScrollWidth).toBeLessThanOrEqual(layoutMetrics.innerWidth);
  expect(layoutMetrics.bodyScrollWidth).toBeLessThanOrEqual(layoutMetrics.innerWidth);
});

test('billing workspace keeps plan controls and shared command chrome accessible', async ({ page }) => {
  await mockAuthenticatedApi(page, {
    'GET /billing/overview': () =>
      json({
        team_id: 1,
        team_name: 'Northstar Realty',
        subscription: {
          plan_type: 'growth',
          plan_label: 'Growth',
          status: 'active',
          billing_interval: 'monthly',
          seat_count: 4,
          next_billing_date: '2026-05-01T00:00:00Z',
          cancel_at_period_end: false,
          stripe_configured: true,
          checkout_enabled: true,
          portal_enabled: true,
        },
        feature_access: {
          ai_assistant: true,
          smart_drafts: true,
          reply_suggestions: true,
          proactive_assistant: true,
          automation_center: true,
          automation_execution: true,
          sequences: true,
          team_control: true,
          approvals: true,
        },
        usage: [
          {
            metric_key: 'messages',
            label: 'Messages',
            used: 120,
            limit: 500,
            remaining: 380,
            percent_used: 24,
            status: 'ok',
          },
        ],
        plans: [
          {
            plan_type: 'growth',
            label: 'Growth',
            description: 'Best for active teams.',
            price_label: '$299 / month',
            seat_price_label: '$25 / seat',
            team_plan: true,
            features: ['AI assistant', 'Automation center'],
            limits: {},
            highlighted: true,
            current: true,
          },
          {
            plan_type: 'scale',
            label: 'Scale',
            description: 'For larger operations.',
            price_label: '$599 / month',
            seat_price_label: '$35 / seat',
            team_plan: true,
            features: ['Team control', 'Approvals'],
            limits: {},
            highlighted: false,
            current: false,
          },
        ],
        invoices: [
          {
            id: 'inv-1',
            amount_paid: 299,
            currency: 'usd',
            status: 'paid',
            hosted_invoice_url: 'https://example.com/invoice/inv-1',
            created_at: '2026-04-01T00:00:00Z',
          },
        ],
      }),
  });

  await page.goto('/billing', { waitUntil: 'domcontentloaded' });

  await expect(page.getByRole('heading', { name: 'Northstar Realty' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Manage Billing' })).toBeVisible();
  await expect(page.getByText('Broker and team plans are coming later. Right now the product is focused on the solo agent workflow.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Start Agent plan' })).toBeVisible();
  await expectPaletteToOpenAndRestore(page);
});

test('notifications workspace keeps triage actions and shared command chrome accessible', async ({ page }) => {
  let notifications = [
    {
      id: 'notif-1',
      type: 'task',
      title: 'Review disclosure packet',
      message: 'A new disclosure packet needs review before sending.',
      priority: 'high',
      created_at: '2026-04-11T08:00:00Z',
      read: false,
      action_path: '/downloads?download=pdf-1&preview=1',
    },
    {
      id: 'notif-2',
      type: 'watch',
      title: 'MLS watch refreshed',
      message: 'Three new listings match your current saved search.',
      priority: 'medium',
      created_at: '2026-04-11T07:00:00Z',
      read: true,
      action_path: '/mls',
    },
  ];

  await mockAuthenticatedApi(page, {
    'GET /notifications': () => json(notifications),
    'POST /notifications/notif-1/read': () => {
      notifications = notifications.map((item) =>
        item.id === 'notif-1' ? { ...item, read: true } : item,
      );
      return json({ ok: true });
    },
  });

  await page.goto('/notifications', { waitUntil: 'domcontentloaded' });

  await expect(page.getByRole('heading', { name: /keep the meaningful alerts visible/i })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Unread' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Open' }).first()).toBeVisible();
  await expect(page.getByRole('button', { name: 'Mark Read' }).first()).toBeVisible();

  await page.getByRole('button', { name: 'Mark Read' }).first().click();
  await expect(page.getByText('Marked Review disclosure packet as read.')).toBeVisible();

  await expectPaletteToOpenAndRestore(page);
});

test('workspace operations desk keeps queue switching and studio access accessible', async ({ page }) => {
  await mockAuthenticatedApi(page, {
    'GET /listings': () =>
      json([
        {
          id: 1,
          address: '123 Ocean View Ave',
          city: 'Los Angeles',
          neighborhood: 'Pacific Palisades',
          price: 1250000,
          status: 'active',
          property_type: 'single_family',
          beds: 4,
          baths: 3,
          sqft: 2450,
          image_url: null,
          created_at: '2026-04-01T10:00:00Z',
        },
      ]),
    'GET /leads': () =>
      json([
        {
          id: 1,
          name: 'Rzwan Aziz',
          stage: 'active',
          heat_score: 'hot',
          reply_needed: true,
          next_best_action: 'Call today',
          property_address: '123 Ocean View Ave',
          latest_message_preview: 'Any updates?',
          ai_summary: 'High intent buyer',
          email: 'riz@northstarrealty.ai',
          phone: '555-111-2222',
          source: 'Referral',
          created_at: '2026-04-01T10:00:00Z',
        },
      ]),
    'GET /history/recent?limit=24': () =>
      json([
        {
          kind: 'listing',
          created_at: '2026-04-01T10:00:00Z',
          input: { address: '123 Ocean View Ave' },
          output: { headline: 'Ocean View stunner' },
        },
      ]),
    'GET /dashboard/stats': () =>
      json({
        active_listings: 1,
        hot_leads_count: 1,
        deals_at_risk_count: 1,
        recommendations: [],
        due_today_tasks: [],
        hot_leads: [
          {
            id: 1,
            name: 'Rzwan Aziz',
            stage: 'active',
            heat_score: 'hot',
            reply_needed: true,
            next_best_action: 'Call today',
            property_address: '123 Ocean View Ave',
            latest_message_preview: 'Any updates?',
            ai_summary: 'High intent buyer',
            email: 'riz@northstarrealty.ai',
            phone: '555-111-2222',
            source: 'Referral',
            created_at: '2026-04-01T10:00:00Z',
          },
        ],
        at_risk_deals: [
          {
            id: 1,
            title: '123 Ocean View Ave escrow',
            client_name: 'Rzwan Aziz',
            stage: 'offer',
            deal_value: 1250000,
            at_risk: true,
            next_action: 'Reconfirm lender timeline',
          },
        ],
        featured_listings: [
          {
            id: 1,
            address: '123 Ocean View Ave',
            city: 'Los Angeles',
            neighborhood: 'Pacific Palisades',
            price: 1250000,
            status: 'active',
            property_type: 'single_family',
            beds: 4,
            baths: 3,
            sqft: 2450,
            image_url: null,
            created_at: '2026-04-01T10:00:00Z',
          },
        ],
        notifications: [
          {
            id: 'notif-1',
            title: 'New lead reply',
            message: 'Rzwan replied to your last note.',
            created_at: '2026-04-01T11:00:00Z',
            type: 'lead',
            priority: 'high',
          },
        ],
        mls_watch_summaries: [],
      }),
    'GET /listings/feed/opportunities': () =>
      json([
        {
          id: 'opp-1',
          listing_id: 1,
          title: 'Price drop follow-up',
          summary: 'Reach out to matched buyers.',
          description: 'Follow up on a fresh opportunity.',
          priority: 'high',
        },
      ]),
    'GET /notifications': () =>
      json([
        {
          id: 'notif-1',
          title: 'New lead reply',
          message: 'Rzwan replied to your last note.',
          created_at: '2026-04-01T11:00:00Z',
          type: 'lead',
          priority: 'high',
        },
      ]),
    'GET /workspace/views': () => json([]),
    'GET /listings/1': () =>
      json({
        id: 1,
        address: '123 Ocean View Ave',
        city: 'Los Angeles',
        neighborhood: 'Pacific Palisades',
        price: 1250000,
        status: 'active',
        property_type: 'single_family',
        hoa_information: 'No HOA',
        beds: 4,
        baths: 3,
        sqft: 2450,
        image_urls: [],
        generated_assets: [],
      }),
  });

  await page.goto('/workspace', { waitUntil: 'domcontentloaded' });

  await expect(page.getByRole('heading', { name: 'Workspace' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Choose a queue' })).toBeVisible();
  await expect(page.getByRole('button', { name: /Inventory/i })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByRole('link', { name: 'Open Studio' }).first()).toHaveAttribute('href', '/workspace/studio');
  await expect(page.getByText('Studio runs separately')).toBeVisible();

  await page.getByRole('button', { name: /Opportunities/i }).click();
  await expect(page.getByRole('button', { name: /Opportunities/i })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByText('Price drop follow-up').first()).toBeVisible();

  await expectPaletteToOpenAndRestore(page);
});
