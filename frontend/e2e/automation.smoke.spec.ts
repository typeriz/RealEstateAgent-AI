import { expect, test } from './fixtures';
import { mockAuthenticatedApi } from './api';

test('automation route presents the single-user unavailable state without bootstrapping broker APIs', async ({ page }) => {
  await mockAuthenticatedApi(page, {});

  await page.goto('/automation', { waitUntil: 'domcontentloaded' });

  await expect(page.getByRole('heading', { name: 'Automation workspace unavailable' })).toBeVisible();
  await expect(page.getByText(/single-user mode/i)).toBeVisible();
  await expect(page.getByRole('link', { name: 'Open Tasks' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Go to Today' })).toBeVisible();
});
