import { expect, test } from './fixtures';

test('login page loads through the deterministic local harness', async ({ page }) => {
  const response = await page.goto('/login', { waitUntil: 'domcontentloaded' });

  expect(response).not.toBeNull();
  expect(response?.ok()).toBeTruthy();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole('heading', { name: 'Sign in to your team workspace' })).toBeVisible();
  await expect(page.getByLabel('Email')).toHaveValue('riz@northstarrealty.ai');
  await expect(page.getByLabel('Password')).toHaveValue('Password123!');
  await expect(page.getByRole('button', { name: 'Sign In' })).toBeEnabled();
});
