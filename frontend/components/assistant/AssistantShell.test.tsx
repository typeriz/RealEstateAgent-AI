import '@testing-library/jest-dom';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import AssistantShell from './AssistantShell';

jest.mock('next/navigation', () => ({
  usePathname: () => '/workspace',
  useRouter: () => ({ push: jest.fn() }),
}));

const fetchJson = jest.fn();
const sendJson = jest.fn();
const updateJson = jest.fn();
const streamJsonEvents = jest.fn();

jest.mock('@/lib/api', () => ({
  fetchJson: (...args: unknown[]) => fetchJson(...args),
  sendJson: (...args: unknown[]) => sendJson(...args),
  updateJson: (...args: unknown[]) => updateJson(...args),
  streamJsonEvents: (...args: unknown[]) => streamJsonEvents(...args),
}));

describe('AssistantShell', () => {
  beforeEach(() => {
    fetchJson.mockReset();
    sendJson.mockReset();
    updateJson.mockReset();
    streamJsonEvents.mockReset();
    window.localStorage.clear();
    window.sessionStorage.clear();

    fetchJson.mockImplementation((path: string) => {
      if (path === '/assistant/providers/status') {
        return Promise.resolve({
          selected_provider: 'fallback',
          selected_model: 'deterministic-fallback',
          fallback_provider: 'fallback',
          providers: [{ id: 'fallback', label: 'Fallback', configured: true }],
        });
      }
      if (path === '/assistant/preferences') {
        return Promise.resolve({
          preferred_provider: 'fallback',
          preferred_model: 'deterministic-fallback',
          preferred_ollama_model: null,
          assistant_name: 'Avery',
          tone_style: 'executive',
          confirm_high_risk_actions: true,
        });
      }
      if (path === '/assistant/daily-brief') {
        return Promise.resolve({
          summary: 'No urgent priorities right now.',
          priority_items: [],
          priority_groups: [],
        });
      }
      return Promise.reject(new Error(`unexpected fetch ${path}`));
    });

    sendJson.mockImplementation((path: string) => {
      if (path === '/assistant/sessions') {
        return Promise.resolve({ id: 'session-1', route: '/workspace', entity_context: {}, messages: [] });
      }
      if (path === '/assistant/sessions/session-1/actions/action-1/confirm') {
        return Promise.resolve({
          id: 'action-1',
          tool_name: 'createTask',
          title: 'Task created',
          description: 'Call John was added.',
          status: 'completed',
          requires_confirmation: false,
          route: '/tasks?task=12',
          result_payload: { workflow: { type: 'task.edit', task_id: 12 } },
        });
      }
      return Promise.reject(new Error(`unexpected send ${path}`));
    });
  });

  it('streams assistant content into the panel transcript', async () => {
    const user = userEvent.setup();
    streamJsonEvents.mockImplementation(async (_path: string, _body: unknown, handlers: { onDelta?: (payload: { content?: string }) => void; onComplete: (payload: unknown) => void }) => {
      handlers.onDelta?.({ content: 'Drafting ' });
      handlers.onDelta?.({ content: 'your follow-up.' });
      handlers.onComplete({
        id: 'assistant-1',
        role: 'assistant',
        content: 'Drafting your follow-up.',
        suggested_prompts: [],
        actions: [],
        created_at: new Date().toISOString(),
      });
    });

    render(<AssistantShell />);

    await user.click(screen.getByRole('button', { name: /assistant/i }));
    await user.type(screen.getByPlaceholderText(/Create a task to call John/i), 'Draft an email');
    await user.click(screen.getByRole('button', { name: 'Send' }));

    await waitFor(() => expect(screen.getByText('Drafting your follow-up.')).toBeInTheDocument());
    expect(streamJsonEvents).toHaveBeenCalled();
  });

  it('confirms an assistant action and updates the action card status', async () => {
    fetchJson.mockImplementation((path: string) => {
      if (path === '/assistant/sessions/session-1') {
        return Promise.resolve({
          id: 'session-1',
          route: '/workspace',
          entity_context: {},
          messages: [
            {
              id: 'assistant-2',
              role: 'assistant',
              content: 'I prepared a task for you.',
              suggested_prompts: [],
              actions: [
                {
                  id: 'action-1',
                  tool_name: 'createTask',
                  title: 'Confirm createTask',
                  description: 'Review and confirm: Call John',
                  status: 'pending_confirmation',
                  requires_confirmation: true,
                  route: '/tasks',
                  result_payload: {},
                },
              ],
              created_at: new Date().toISOString(),
            },
          ],
        });
      }
      if (path === '/assistant/providers/status') {
        return Promise.resolve({
          selected_provider: 'fallback',
          selected_model: 'deterministic-fallback',
          fallback_provider: 'fallback',
          providers: [{ id: 'fallback', label: 'Fallback', configured: true }],
        });
      }
      if (path === '/assistant/preferences') {
        return Promise.resolve({
          preferred_provider: 'fallback',
          preferred_model: 'deterministic-fallback',
          preferred_ollama_model: null,
          assistant_name: 'Avery',
          tone_style: 'executive',
          confirm_high_risk_actions: true,
        });
      }
      if (path === '/assistant/daily-brief') {
        return Promise.resolve({
          summary: 'No urgent priorities right now.',
          priority_items: [],
          priority_groups: [],
        });
      }
      return Promise.reject(new Error(`unexpected fetch ${path}`));
    });
    window.localStorage.setItem('assistant-session-id', 'session-1');

    const user = userEvent.setup();
    render(<AssistantShell />);

    await user.click(screen.getByRole('button', { name: /assistant/i }));
    await user.click(await screen.findByRole('button', { name: 'Confirm' }));

    await waitFor(() => expect(screen.getByRole('button', { name: 'Open Tasks' })).toBeInTheDocument());
    expect(screen.getByText('completed')).toBeInTheDocument();
  });
});
