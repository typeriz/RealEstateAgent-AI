import { Buffer } from 'node:buffer';

import { expect, test } from './fixtures';
import { json, mockAuthenticatedApi } from './api';

const MINIMAL_PNG_BYTES = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO7Z0X8AAAAASUVORK5CYII=',
  'base64',
);

const tasks = [
  {
    id: 1,
    title: 'Confirm showing time',
    due_date: '2026-04-11T16:00:00.000Z',
    priority: 'high',
    status: 'open',
    review_state: 'new',
    recurring_rule: 'none',
    related_entity_type: 'lead',
    related_entity_id: 7,
    origin_type: 'assistant',
    origin_id: 'origin-1',
    origin_title: 'Reply queue',
    origin_action_path: '/command-center',
    notes: 'Offer two time slots.',
    created_at: '2026-04-10T15:00:00.000Z',
    updated_at: '2026-04-10T15:30:00.000Z',
  },
  {
    id: 3,
    title: 'Coordinate photographer',
    due_date: '2026-04-12T17:00:00.000Z',
    priority: 'medium',
    status: 'in_progress',
    review_state: 'reviewed',
    recurring_rule: 'none',
    related_entity_type: 'listing',
    related_entity_id: 21,
    origin_type: 'assistant',
    origin_id: 'origin-3',
    origin_title: 'Listing launch',
    origin_action_path: '/command-center',
    notes: 'Confirm the twilight shoot window.',
    created_at: '2026-04-10T14:00:00.000Z',
    updated_at: '2026-04-10T14:30:00.000Z',
  },
];

const mlsListingSummary = {
  mlsId: 'mls-123',
  address: { full: '123 Main St, Los Angeles, CA', city: 'Los Angeles', state: 'CA' },
  listPrice: 1250000,
  status: 'Active',
  photos: ['https://example.com/1.jpg', 'https://example.com/2.jpg'],
  bedrooms: 3,
  bathrooms: 2,
  property: { area: 1800 },
  listDate: '2026-04-10T00:00:00.000Z',
  remarks: 'Bright and renovated.',
  agent: { firstName: 'Jane', lastName: 'Doe' },
  office: { name: 'Example Realty' },
};

test('keyboard users can open command surfaces and task details from the tasks workspace', async ({ page }) => {
  await mockAuthenticatedApi(page, {
    'GET /tasks': () => json(tasks),
  });

  await page.goto('/tasks', { waitUntil: 'domcontentloaded' });

  const chromeLauncher = page.getByRole('button', { name: 'Open assistant' });
  await chromeLauncher.focus();

  await page.keyboard.press('Control+K');
  await expect(page.getByRole('dialog', { name: 'Jump, create, and resume work' })).toBeVisible();
  await expect(
    page.getByPlaceholder('Search routes, flows, pinned records, or recent actions'),
  ).toBeFocused();

  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog', { name: 'Jump, create, and resume work' })).toHaveCount(0);
  await expect(chromeLauncher).toBeFocused();

  await chromeLauncher.focus();
  await page.waitForTimeout(250);
  await page.evaluate(() => {
    window.dispatchEvent(new CustomEvent('system:open-create'));
  });
  const quickMenuDialog = page.getByRole('dialog', { name: 'Choose a destination' });
  await expect(quickMenuDialog).toBeVisible();
  await expect(quickMenuDialog).toBeFocused();

  await page.keyboard.press('Escape');
  await expect(quickMenuDialog).toHaveCount(0);
  await expect(chromeLauncher).toBeFocused();

  await page.getByRole('button', { name: /^All$/ }).click();
  const taskRow = page.getByRole('button', { name: 'Open details for Coordinate photographer' });
  await taskRow.focus();
  await page.keyboard.press('Enter');

  await expect(page.getByLabel('Detail status')).toHaveValue('in_progress');
  await expect(page.getByLabel('Detail title')).toHaveValue('Coordinate photographer');
});

test('listing creation and MLS detail keep keyboard upload and labeled photo switching intact', async ({ page }) => {
  await mockAuthenticatedApi(page, {
    'GET /leads': () => json([]),
    'GET /mls/opportunities': () => json([]),
    'GET /workspace/views?route=mls': () => json([]),
    'GET /mls/watches/history': () => json([]),
    'GET /mls/listings?limit=12&offset=0': () =>
      json({
        items: [mlsListingSummary],
        total_count: 1,
      }),
    'GET /mls/listings/mls-123': () => json(mlsListingSummary),
  });

  await page.goto('/listings/new', { waitUntil: 'domcontentloaded' });

  const uploadButton = page.getByRole('button', { name: /click to upload property highlights/i });
  await uploadButton.focus();
  const fileChooserPromise = page.waitForEvent('filechooser');
  await page.keyboard.press('Enter');
  const fileChooser = await fileChooserPromise;
  await fileChooser.setFiles({
    name: 'front-elevation.png',
    mimeType: 'image/png',
    buffer: MINIMAL_PNG_BYTES,
  });

  await expect(page.getByText('front-elevation.png')).toBeVisible();

  await page.goto('/mls', { waitUntil: 'domcontentloaded' });
  await expect(page.getByRole('button', { name: /123 Main St, Los Angeles, CA/i })).toBeVisible();
  await page.getByRole('button', { name: /123 Main St, Los Angeles, CA/i }).click();

  const firstPhotoButton = page.getByRole('button', { name: 'View photo 1 of 2' });
  const secondPhotoButton = page.getByRole('button', { name: 'View photo 2 of 2' });
  await expect(firstPhotoButton).toHaveAttribute('aria-pressed', 'true');
  await expect(secondPhotoButton).toHaveAttribute('aria-pressed', 'false');

  await secondPhotoButton.click();
  await expect(firstPhotoButton).toHaveAttribute('aria-pressed', 'false');
  await expect(secondPhotoButton).toHaveAttribute('aria-pressed', 'true');
});
