import { expect, test } from './fixtures';
import { json, mockAuthenticatedApi } from './api';

test('mail workspace does not overflow horizontally on mobile', async ({ page }) => {
  await mockAuthenticatedApi(page, {
    'GET /integrations/mail': () =>
      json({
        providers: [],
        callback_ready: false,
        message: 'No provider connected.',
      }),
    'GET /dashboard/stats': () =>
      json({
        recommendations: [],
        hot_leads: [],
        at_risk_deals: [],
      }),
    'GET /integrations/mail/messages': () => json({ messages: [] }),
    'GET /integrations/mail/messages?folder=sent': () => json({ messages: [] }),
    'GET /integrations/mail/drafts': () => json({ drafts: [] }),
    'GET /integrations/mail/signature': () =>
      json({
        sign_off: null,
        name: null,
        title: null,
        mls_id: null,
        phone: null,
        brokerage_label: null,
        sender_email: null,
        text_preview: '',
        html_preview: '',
        logo: null,
      }),
  });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/mail', { waitUntil: 'domcontentloaded' });

  await expect(page.getByRole('heading', { name: /inbox-first communication/i })).toBeVisible();
  const metrics = await page.evaluate(() => ({
    docScrollWidth: document.documentElement.scrollWidth,
    bodyScrollWidth: document.body.scrollWidth,
    viewportWidth: document.documentElement.clientWidth,
  }));

  expect(Math.max(metrics.docScrollWidth, metrics.bodyScrollWidth)).toBeLessThanOrEqual(metrics.viewportWidth + 1);
});
