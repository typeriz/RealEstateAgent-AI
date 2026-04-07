import { expect, test } from './fixtures';
import { json, mockAuthenticatedApi } from './api';

test('calendar month view keeps dense days readable and exposes overflow focus', async ({ page }) => {
  const now = new Date();
  const baseStart = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 9, 0, 0, 0);
  const crowdedEvents = Array.from({ length: 5 }, (_, index) => ({
    id: `evt-${index + 1}`,
    title: `Month-view strategy session ${index + 1} for disclosure review`,
    starts_at: new Date(baseStart.getTime() + index * 60 * 60 * 1000).toISOString(),
    ends_at: new Date(baseStart.getTime() + (index + 1) * 60 * 60 * 1000).toISOString(),
    location: `Conference Room ${index + 1}`,
    web_link: `https://calendar.google.com/event?eid=evt-${index + 1}`,
  }));

  await mockAuthenticatedApi(page, {
    'GET /tasks': () => json([]),
    'GET /leads': () => json([]),
    'GET /integrations/calendar/events': () =>
      json({
        provider: 'gmail',
        account_email: 'ziza.mailer@gmail.com',
        events: crowdedEvents,
      }),
  });

  await page.goto('/calendar', { waitUntil: 'domcontentloaded' });

  await expect(page.getByRole('heading', { name: 'Calendar workspace' })).toBeVisible();
  await page.getByRole('button', { name: /^Month\b/i }).click();

  const visibleMonthEvent = page.locator('[title^="Month-view strategy session 1 for disclosure review"]');
  const hiddenMonthEvent = page.locator('[title^="Month-view strategy session 4 for disclosure review"]');

  await expect(visibleMonthEvent).toBeVisible();
  await expect(hiddenMonthEvent).toHaveCount(0);

  const overflow = page.getByRole('button', { name: '+2 more' });
  await expect(overflow).toBeVisible();
  await overflow.click();

  await expect(page.getByRole('button', { name: 'Clear day focus' })).toBeVisible();
  await expect(page.getByText('Month-view strategy session 5 for disclosure review').first()).toBeVisible();
});
