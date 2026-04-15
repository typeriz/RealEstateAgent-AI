import { expect, test } from './fixtures';
import { json, mockAuthenticatedApi } from './api';

const MINIMAL_PDF_BYTES = Buffer.from(
  '%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Pages /Count 0 >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n',
  'utf8',
);

test('command center keeps document review affordances and staged attachments visible', async ({ page }) => {
  await page.addInitScript(() => {
    window.localStorage.setItem('assistant-session-id', 'session-1');
  });

  await mockAuthenticatedApi(page, {
    'GET /assistant/providers/status': () =>
      json({
        selected_provider: 'ollama',
        selected_model: 'gemma4-26b-unsloth:latest',
        fallback_provider: 'ollama',
        providers: [
          {
            id: 'ollama',
            label: 'Ollama',
            configured: true,
            healthy: true,
            selected: true,
            model: 'gemma4-26b-unsloth:latest',
            capabilities: {
              supports_streaming: true,
              supports_json_mode: true,
              supports_native_tool_calling: false,
            },
          },
        ],
      }),
    'GET /assistant/preferences': () =>
      json({
        preferred_provider: 'ollama',
        preferred_model: 'gemma4-26b-unsloth:latest',
        assistant_name: 'Ziza',
        tone_style: 'warm',
        confirm_high_risk_actions: true,
        assistant_auto_mode: 'assist',
        learning_enabled: true,
      }),
    'GET /assistant/sessions': () =>
      json([
        {
          id: 'session-1',
          title: 'Client thread',
          route: '/command-center',
          summary: 'Disclosure review',
          created_at: '2026-04-03T18:00:00Z',
          updated_at: '2026-04-03T18:10:00Z',
        },
      ]),
    'GET /assistant/sessions/session-1': () =>
      json({
        id: 'session-1',
        title: 'Client thread',
        route: '/command-center',
        entity_context: {},
        summary: null,
        created_at: '2026-04-03T18:00:00Z',
        updated_at: '2026-04-03T18:10:00Z',
        attachments: [],
        messages: [
          {
            id: 'assistant-1',
            role: 'assistant',
            content: 'I can review the disclosure packet and extract next steps.',
            suggested_prompts: [],
            actions: [],
            attachments: [
              {
                id: 'att-1',
                file_name: 'disclosures.pdf',
                original_filename: 'disclosures.pdf',
                kind: 'pdf',
                size_bytes: 4096,
                content_type: 'application/pdf',
                url: 'https://example.com/disclosures.pdf',
                caption: 'Disclosure packet uploaded.',
              },
            ],
            created_at: '2026-04-03T18:10:00Z',
          },
        ],
      }),
    'GET /assistant/daily-brief': () =>
      json({
        summary: 'Keep disclosure follow-through moving.',
        hot_leads_count: 1,
        overdue_tasks_count: 0,
        upcoming_events_count: 1,
        deals_at_risk_count: 0,
        unread_messages_count: 0,
        pending_documents_count: 1,
        generated_at: '2026-04-03T18:10:00Z',
        priority_items: [],
      }),
    'GET /assistant/learning/insights': () =>
      json({
        learning_enabled: true,
        summary: 'Learning in progress.',
        highlights: [],
        message_insights: [],
        priority_insights: [],
        auto_mode_insights: [],
        sample_count: 0,
        updated_at: null,
      }),
    'GET /proactive/recommendations?surface=command_center&limit=5': () => json([]),
  });

  await page.goto('/command-center', { waitUntil: 'domcontentloaded' });

  await expect(page.getByText('Analysis-ready')).toBeVisible();
  await expect(page.getByText('Thread context preserved')).toBeVisible();
  await expect(page.getByText('Document Snapshot')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Summarize this PDF' })).toBeVisible();

  await page.locator('input[type="file"]').setInputFiles({
    name: 'buyer-disclosures.pdf',
    mimeType: 'application/pdf',
    buffer: MINIMAL_PDF_BYTES,
  });

  await expect(page.getByRole('status')).toContainText(/1 attachment/i);
  const stagedAttachments = page.getByTestId('staged-attachments');
  const stagedPdf = stagedAttachments.getByTestId('staged-attachment').filter({ hasText: 'buyer-disclosures.pdf' });
  await expect(stagedAttachments).toBeVisible();
  await expect(stagedPdf).toHaveCount(1);
  await expect(stagedPdf).toContainText('buyer-disclosures.pdf');
  await expect(stagedPdf).toContainText(/pdf/i);
  await expect(stagedPdf).toContainText(/queued/i);
  await expect(stagedPdf).toContainText('Will upload when you send. The assistant can then classify it, pull key dates, and suggest follow-up actions.');
  await expect(page.getByText('Documents stay linked to this thread after upload.')).toBeVisible();
});

