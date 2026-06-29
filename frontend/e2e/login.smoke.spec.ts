import { expect, test } from './fixtures';

test('login page loads through the deterministic local harness', async ({ page }) => {
  const response = await page.goto('/login', { waitUntil: 'domcontentloaded' });

  expect(response).not.toBeNull();
  expect(response?.ok()).toBeTruthy();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole('heading', { name: 'Sign in to your workspace' })).toBeVisible();
  await expect(page.getByLabel('Email')).toHaveValue('');
  await expect(page.getByLabel('Password')).toHaveValue('');
  await expect(page.getByRole('button', { name: 'Sign In' })).toBeEnabled();
});

test('login submits on the first click and surfaces invalid credential errors', async ({ page }) => {
  let loginAttempts = 0;

  await page.route('**/api/auth/login', async (route) => {
    loginAttempts += 1;
    await route.fulfill({
      status: 401,
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ detail: 'Invalid credentials' }),
    });
  });

  await page.goto('/login', { waitUntil: 'domcontentloaded' });

  await page.getByLabel('Email').fill('demo.owner@example.test');
  await page.getByLabel('Password').fill('OpenSourceDemoPass!42');
  await page.getByRole('button', { name: 'Sign In' }).click();

  await expect.poll(() => loginAttempts).toBe(1);
  await expect(page.getByText('Invalid credentials')).toBeVisible();
});
