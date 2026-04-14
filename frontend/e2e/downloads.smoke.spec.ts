import { expect, test } from './fixtures';
import { json, mockAuthenticatedApi, text } from './api';

test('downloads shelf previews artifacts and keeps reuse controls available', async ({ page }) => {
  await mockAuthenticatedApi(page, {
    'GET /downloads?sort=newest': () =>
      json({
        items: [
          {
            id: 'pdf-1',
            filename: 'dummy-disclosure-package.pdf',
            mime_type: 'application/pdf',
            file_size: 1328,
            category: 'pdf',
            source_label: 'test_fixture',
            assistant_accessible: true,
            metadata_url: '/api/downloads/pdf-1',
            file_url: '/api/downloads/pdf-1/file',
            app_url: '/downloads?download=pdf-1',
            created_at: '2026-03-31T20:00:00Z',
          },
        ],
      }),
    'GET /downloads/pdf-1/file?disposition=inline': () =>
      text('%PDF-1.4 smoke fixture', 'application/pdf'),
  });

  await page.goto('/downloads?download=pdf-1&preview=1', { waitUntil: 'domcontentloaded' });

  await expect(
    page.getByRole('heading', { name: 'A managed shelf for files the app generates and TC can reuse.' }),
  ).toBeVisible();
  await expect(page.getByRole('heading', { name: 'dummy-disclosure-package.pdf' })).toBeVisible();
  await expect(page.getByText('Assistant-ready artifact that can be reused in chat and email workflows.')).toBeVisible();
  await expect(page.getByText('pdf preview')).toBeVisible();
  await expect(page.locator('iframe')).toHaveAttribute('src', /^blob:/);
  await expect(page.getByRole('button', { name: 'Attach to Email' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Ask Assistant to Review' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Find Similar Files' })).toBeVisible();
});
