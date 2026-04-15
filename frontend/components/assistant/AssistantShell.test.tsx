import '@testing-library/jest-dom';
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { within } from '@testing-library/react';

import AssistantShell from './AssistantShell';

jest.mock('next/navigation', () => ({
  usePathname: () => '/workspace',
  useRouter: () => ({ push: jest.fn() }),
}));

const fetchJson = jest.fn();
const sendJson = jest.fn();
const updateJson = jest.fn();
const streamJsonEvents = jest.fn();
const resolveApiUrl = jest.fn((path: string) => `resolved:${path}`);

jest.mock('@/lib/api', () => ({
  fetchJson: (path: string, init?: RequestInit) => fetchJson(path, init),
  resolveApiUrl: (path: string) => resolveApiUrl(path),
  sendJson: (path: string, body?: unknown) => sendJson(path, body),
  updateJson: (path: string, body?: unknown) => updateJson(path, body),
  streamJsonEvents: (path: string, body: unknown, handlers: unknown) => streamJsonEvents(path, body, handlers),
}));

function buildAgentRun(overrides: Record<string, unknown> = {}) {
  const waitingStep = {
    id: 'step-6',
    step_index: 6,
    step_type: 'approval',
    title: 'Stage the outbound follow-up',
    description: 'Pause before sending a message to Jamie Buyer.',
    status: 'waiting_approval',
    tool_name: 'sendLeadMessage',
    tool_arguments: { lead_reference: '1', channel: 'sms' },
    result_payload: { body: 'Hi Jamie, checking in.' },
    requires_approval: true,
    approval_action_id: 'step-6',
    created_at: new Date().toISOString(),
  };

  return {
    id: 'run-1',
    session_id: 'session-1',
    status: 'awaiting_approval',
    mode: 'assist',
    goal: {
      type: 'handle_lead',
      goal: 'Handle this lead',
      scope: 'Jamie Buyer',
      source_message: 'Handle this lead',
    },
    context: {
      lead: {
        id: 1,
        name: 'Jamie Buyer',
      },
    },
    plan: {
      summary: 'Review Jamie Buyer, prepare the next task, and pause before sending outbound follow-up.',
      success_criteria: ['Lead context reviewed', 'Next-step task prepared', 'Follow-up staged'],
      steps: [
        {
          id: 'step-4',
          step_type: 'tool',
          title: 'Create a follow-up task',
          description: 'Prepare the next internal follow-up task.',
          status: 'completed',
          tool_name: 'createTask',
          tool_arguments: {},
          requires_approval: false,
          result_payload: {},
          error_message: null,
        },
        {
          id: 'step-6',
          step_type: 'approval',
          title: waitingStep.title,
          description: waitingStep.description,
          status: waitingStep.status,
          tool_name: waitingStep.tool_name,
          tool_arguments: waitingStep.tool_arguments,
          requires_approval: true,
          result_payload: waitingStep.result_payload,
          error_message: null,
        },
      ],
    },
    state: {
      status: 'awaiting_approval',
      current_step_index: 6,
      waiting_on: 'Stage the outbound follow-up',
      last_error: null,
    },
    steps: [
      {
        id: 'step-4',
        step_index: 4,
        step_type: 'tool',
        title: 'Create a follow-up task',
        description: 'Prepare the next internal follow-up task.',
        status: 'completed',
        tool_name: 'createTask',
        tool_arguments: {},
        result_payload: {},
        requires_approval: false,
        created_at: new Date().toISOString(),
      },
      waitingStep,
    ],
    summary: {
      headline: 'Paused: Handle this lead',
      bullets: ['Create a follow-up task'],
      waiting_for: 'Stage the outbound follow-up',
    },
    pending_decision: {
      target_step_id: 'step-6',
      title: 'Stage the outbound follow-up',
      tool_name: 'sendLeadMessage',
      preview: { body: 'Hi Jamie, checking in.' },
    },
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    completed_at: null,
    ...overrides,
  };
}

describe('AssistantShell', () => {
  beforeEach(() => {
    fetchJson.mockReset();
    sendJson.mockReset();
    updateJson.mockReset();
    streamJsonEvents.mockReset();
    resolveApiUrl.mockClear();
    window.localStorage.clear();
    window.sessionStorage.clear();

    fetchJson.mockImplementation((path: string) => {
      if (path === '/assistant/providers/status') {
        return Promise.resolve({
          selected_provider: 'ollama',
          selected_model: 'gemma4-26b-unsloth:latest',
          fallback_provider: 'fallback',
          providers: [{ id: 'ollama', label: 'Ziza', configured: true, selected: true }],
        });
      }
      if (path === '/assistant/preferences') {
        return Promise.resolve({
          preferred_provider: 'ollama',
          preferred_model: 'gemma4-26b-unsloth:latest',
          preferred_ollama_model: null,
          assistant_name: 'Avery',
          tone_style: 'executive',
          confirm_high_risk_actions: true,
          assistant_auto_mode: 'assist',
          learning_enabled: true,
        });
      }
      if (path === '/assistant/learning/insights') {
        return Promise.resolve({
          learning_enabled: true,
          summary: 'The assistant is still gathering outcome data.',
          highlights: [],
          message_insights: [],
          priority_insights: [],
          auto_mode_insights: [],
          sample_count: 0,
          updated_at: null,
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
    streamJsonEvents.mockImplementation(async (
      _path: string,
      _body: unknown,
      handlers: {
        onStatus?: (payload: { text?: string }) => void;
        onDelta?: (payload: { content?: string }) => void;
        onRunUpdate?: (payload: unknown) => void;
        onComplete: (payload: unknown) => void;
      },
    ) => {
      handlers.onStatus?.({ text: 'Planning agent run...' });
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
    expect(screen.getByRole('tab', { name: 'Chat' })).toHaveAttribute('aria-selected', 'true');
    await user.type(screen.getByPlaceholderText(/Handle this lead/i), 'Draft an email');
    await user.click(screen.getByRole('button', { name: 'Send' }));

    await waitFor(() => expect(screen.getByText('Drafting your follow-up.')).toBeInTheDocument());
    expect(streamJsonEvents).toHaveBeenCalled();
  });

  it('toggles the popup closed when the shell dispatches a toggle event twice', async () => {
    render(<AssistantShell />);

    await act(async () => {
      window.dispatchEvent(new CustomEvent('assistant:set-context', {
        detail: { toggle: true, prompt: 'What should I focus on next?' },
      }));
    });

    const panel = document.querySelector('aside');
    expect(panel?.className).toContain('panelOpen');

    await act(async () => {
      window.dispatchEvent(new CustomEvent('assistant:set-context', {
        detail: { toggle: true, prompt: 'What should I focus on next?' },
      }));
    });

    expect(panel?.className).not.toContain('panelOpen');
  });

  it('closes the popup when the shell dispatches an explicit close event', async () => {
    render(<AssistantShell />);

    await act(async () => {
      window.dispatchEvent(new CustomEvent('assistant:set-open', {
        detail: { open: true, prompt: 'What should I focus on next?' },
      }));
    });

    const panel = document.querySelector('aside');
    expect(panel?.className).toContain('panelOpen');

    await act(async () => {
      window.dispatchEvent(new CustomEvent('assistant:set-open', {
        detail: { open: false },
      }));
    });

    expect(panel?.className).not.toContain('panelOpen');
  });

  it('renders live agent-run updates in the popup transcript', async () => {
    const user = userEvent.setup();
    const run = buildAgentRun();
    streamJsonEvents.mockImplementation(async (
      _path: string,
      _body: unknown,
      handlers: {
        onStatus?: (payload: { text?: string }) => void;
        onDelta?: (payload: { content?: string }) => void;
        onRunUpdate?: (payload: unknown) => void;
        onComplete: (payload: unknown) => void;
      },
    ) => {
      handlers.onStatus?.({ text: 'Planning agent run...' });
      handlers.onRunUpdate?.(run);
      handlers.onComplete({
        id: 'assistant-runtime',
        role: 'assistant',
        content: 'Paused: Handle this lead\n- Create a follow-up task\nWaiting for approval: Stage the outbound follow-up',
        suggested_prompts: ['Confirm that'],
        actions: [],
        attachments: [],
        agent_run: run,
        created_at: new Date().toISOString(),
      });
    });

    render(<AssistantShell />);

    await user.click(screen.getByRole('button', { name: /assistant/i }));
    await user.type(screen.getByPlaceholderText(/Handle this lead/i), 'Handle this lead');
    await user.click(screen.getByRole('button', { name: 'Send' }));

    expect(await screen.findByText('Agent Run')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Handle this lead' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Confirm' })).toBeInTheDocument();
  });

  it('sends page_context and renders a page review card for current-screen prompts', async () => {
    const user = userEvent.setup();
    streamJsonEvents.mockImplementation(async (
      _path: string,
      body: { context?: { page_context?: { page_title?: string } } },
      handlers: {
        onComplete: (payload: unknown) => void;
      },
    ) => {
      expect(body.context?.page_context?.page_title).toBe('Workspace');
      handlers.onComplete({
        id: 'assistant-page-review',
        role: 'assistant',
        content: 'Workspace is focused on 555 Studio Lane.',
        suggested_prompts: [],
        attachments: [],
        actions: [
          {
            id: 'page-review',
            tool_name: 'reviewCurrentPage',
            title: 'Workspace review',
            description: 'Workspace is focused on 555 Studio Lane.',
            status: 'completed',
            requires_confirmation: false,
            route: '/workspace',
            result_payload: {
              type: 'page_review',
              assistant_answer: 'Workspace is focused on 555 Studio Lane.',
              page: {
                title: 'Workspace',
                route: '/workspace',
                focus: '555 Studio Lane',
              },
              key_sections: [
                { title: 'Listing context', summary: '555 Studio Lane · Fremont' },
              ],
              findings: ['The workspace is focused on 555 Studio Lane.'],
              recommended_next_steps: ['Review the selected listing for missing facts or verification gaps.'],
              suggested_prompts: [
                { label: 'Prepare listing copy', prompt: 'Prepare listing copy from what is on this page.' },
              ],
            },
          },
        ],
        created_at: new Date().toISOString(),
      });
    });

    render(<AssistantShell />);

    await act(async () => {
      window.dispatchEvent(new CustomEvent('assistant:set-context', {
        detail: {
          open: true,
          prompt: "what's on this page",
          context: {
            route: '/workspace',
            entity_type: 'listing',
            entity_id: 55,
            page_context: {
              page_key: 'workspace',
              page_title: 'Workspace',
              page_summary: 'Workspace is focused on 555 Studio Lane with the listing studio open.',
              selected_entities: [{ type: 'listing', id: 55, label: '555 Studio Lane' }],
              panels: [{ id: 'listing-context', title: 'Listing context', summary: '555 Studio Lane · Fremont' }],
              visible_actions: ['Generate Draft', 'Save to Inventory'],
              visible_text: ['555 Studio Lane', 'Reusable listing assets'],
              route_hints: ['workspace'],
            },
          },
        },
      }));
    });

    await user.type(screen.getByPlaceholderText(/Handle this lead/i), "what's on this page");
    await user.click(await screen.findByRole('button', { name: 'Send' }));

    expect(await screen.findByText('Workspace')).toBeInTheDocument();
    expect(screen.getByText('The workspace is focused on 555 Studio Lane.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Prepare listing copy' })).toBeInTheDocument();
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
          selected_provider: 'ollama',
          selected_model: 'gemma4-26b-unsloth:latest',
          fallback_provider: 'fallback',
          providers: [{ id: 'ollama', label: 'Ziza', configured: true, selected: true }],
        });
      }
      if (path === '/assistant/preferences') {
        return Promise.resolve({
          preferred_provider: 'ollama',
          preferred_model: 'gemma4-26b-unsloth:latest',
          preferred_ollama_model: null,
          assistant_name: 'Avery',
          tone_style: 'executive',
          confirm_high_risk_actions: true,
          learning_enabled: true,
        });
      }
      if (path === '/assistant/learning/insights') {
        return Promise.resolve({
          learning_enabled: true,
          summary: 'The assistant is still gathering outcome data.',
          highlights: [],
          message_insights: [],
          priority_insights: [],
          auto_mode_insights: [],
          sample_count: 0,
          updated_at: null,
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

  it('shows the oldest transcript message first in the popup shell', async () => {
    fetchJson.mockImplementation((path: string) => {
      if (path === '/assistant/sessions/session-1') {
        return Promise.resolve({
          id: 'session-1',
          route: '/workspace',
          entity_context: {},
          messages: [
            {
              id: 'assistant-older',
              role: 'assistant',
              content: 'Older message',
              suggested_prompts: [],
              actions: [],
              created_at: new Date(Date.now() - 60_000).toISOString(),
            },
            {
              id: 'assistant-newer',
              role: 'assistant',
              content: 'Newest message',
              suggested_prompts: [],
              actions: [],
              created_at: new Date().toISOString(),
            },
          ],
        });
      }
      if (path === '/assistant/providers/status') {
        return Promise.resolve({
          selected_provider: 'ollama',
          selected_model: 'gemma4-26b-unsloth:latest',
          fallback_provider: 'fallback',
          providers: [{ id: 'ollama', label: 'Ziza', configured: true, selected: true }],
        });
      }
      if (path === '/assistant/preferences') {
        return Promise.resolve({
          preferred_provider: 'ollama',
          preferred_model: 'gemma4-26b-unsloth:latest',
          preferred_ollama_model: null,
          assistant_name: 'Avery',
          tone_style: 'executive',
          confirm_high_risk_actions: true,
          learning_enabled: true,
        });
      }
      if (path === '/assistant/learning/insights') {
        return Promise.resolve({
          learning_enabled: true,
          summary: 'The assistant is still gathering outcome data.',
          highlights: [],
          message_insights: [],
          priority_insights: [],
          auto_mode_insights: [],
          sample_count: 0,
          updated_at: null,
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
    const { container } = render(<AssistantShell />);

    await user.click(screen.getByRole('button', { name: /assistant/i }));

    const messageBodies = container.querySelectorAll('article');
    expect(messageBodies).toHaveLength(2);
    expect(within(messageBodies[0] as HTMLElement).getByText('Older message')).toBeInTheDocument();
    expect(within(messageBodies[1] as HTMLElement).getByText('Newest message')).toBeInTheDocument();
  });

  it('applies agent-run approval decisions from the popup shell', async () => {
    const waitingRun = buildAgentRun();
    const completedRun = buildAgentRun({
      status: 'completed',
      state: {
        status: 'completed',
        current_step_index: 7,
        waiting_on: null,
        last_error: null,
      },
      steps: [
        {
          ...waitingRun.steps[0],
        },
        {
          ...(waitingRun.steps[1] as Record<string, unknown>),
          status: 'skipped',
          completed_at: new Date().toISOString(),
        },
      ],
      summary: {
        headline: 'Completed: Handle this lead',
        bullets: ['Create a follow-up task', 'Summarize the run'],
        waiting_for: null,
      },
      pending_decision: {},
      completed_at: new Date().toISOString(),
    });

    fetchJson.mockImplementation((path: string) => {
      if (path === '/assistant/sessions/session-1') {
        return Promise.resolve({
          id: 'session-1',
          route: '/workspace',
          entity_context: {},
          attachments: [],
          messages: [
            {
              id: 'assistant-runtime',
              role: 'assistant',
              content: 'Paused: Handle this lead',
              suggested_prompts: ['Confirm that'],
              actions: [],
              attachments: [],
              agent_run: waitingRun,
              created_at: new Date().toISOString(),
            },
          ],
        });
      }
      if (path === '/assistant/providers/status') {
        return Promise.resolve({
          selected_provider: 'ollama',
          selected_model: 'gemma4-26b-unsloth:latest',
          fallback_provider: 'fallback',
          providers: [{ id: 'ollama', label: 'Ziza', configured: true, selected: true }],
        });
      }
      if (path === '/assistant/preferences') {
        return Promise.resolve({
          preferred_provider: 'ollama',
          preferred_model: 'gemma4-26b-unsloth:latest',
          preferred_ollama_model: null,
          assistant_name: 'Avery',
          tone_style: 'executive',
          confirm_high_risk_actions: true,
          learning_enabled: true,
        });
      }
      if (path === '/assistant/learning/insights') {
        return Promise.resolve({
          learning_enabled: true,
          summary: 'The assistant is still gathering outcome data.',
          highlights: [],
          message_insights: [],
          priority_insights: [],
          auto_mode_insights: [],
          sample_count: 0,
          updated_at: null,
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
      if (path === '/assistant/sessions/session-1/runs/run-1/decision') {
        return Promise.resolve(completedRun);
      }
      return Promise.reject(new Error(`unexpected send ${path}`));
    });

    window.localStorage.setItem('assistant-session-id', 'session-1');

    const user = userEvent.setup();
    render(<AssistantShell />);

    await user.click(screen.getByRole('button', { name: /assistant/i }));
    await user.click(await screen.findByRole('button', { name: 'Safe only' }));

    await waitFor(() => expect(screen.getByText('Completed: Handle this lead')).toBeInTheDocument());
    expect(screen.queryByRole('button', { name: 'Confirm' })).not.toBeInTheDocument();
  });

  it('keeps daily intelligence out of the chat flow until the Intelligence tab is opened', async () => {
    const user = userEvent.setup();
    render(<AssistantShell />);

    await user.click(screen.getByRole('button', { name: /assistant/i }));
    expect(screen.queryByText(/no urgent priorities right now/i)).not.toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: 'Intelligence' }));
    expect(await screen.findByText(/no urgent priorities right now/i)).toBeInTheDocument();
  });

  it('opens settings in a dedicated tab instead of inline in the chat flow', async () => {
    const user = userEvent.setup();
    render(<AssistantShell />);

    await user.click(screen.getByRole('button', { name: /assistant/i }));
    expect(screen.queryByRole('button', { name: 'Save Settings' })).not.toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: 'Settings' }));
    expect(await screen.findByRole('button', { name: 'Save Settings' })).toBeInTheDocument();
    expect(screen.getByLabelText('Learning loop enabled')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Reset Learning' })).toBeInTheDocument();
  });

  it('starts a fresh popup chat when New Chat is pressed', async () => {
    fetchJson.mockImplementation((path: string) => {
      if (path === '/assistant/sessions/session-1') {
        return Promise.resolve({
          id: 'session-1',
          route: '/workspace',
          entity_context: {},
          messages: [
            {
              id: 'assistant-older',
              role: 'assistant',
              content: 'Existing popup history',
              suggested_prompts: [],
              actions: [],
              created_at: new Date().toISOString(),
            },
          ],
        });
      }
      if (path === '/assistant/providers/status') {
        return Promise.resolve({
          selected_provider: 'ollama',
          selected_model: 'gemma4-26b-unsloth:latest',
          fallback_provider: 'fallback',
          providers: [{ id: 'ollama', label: 'Ziza', configured: true, selected: true }],
        });
      }
      if (path === '/assistant/preferences') {
        return Promise.resolve({
          preferred_provider: 'ollama',
          preferred_model: 'gemma4-26b-unsloth:latest',
          preferred_ollama_model: null,
          assistant_name: 'Avery',
          tone_style: 'executive',
          confirm_high_risk_actions: true,
          learning_enabled: true,
        });
      }
      if (path === '/assistant/learning/insights') {
        return Promise.resolve({
          learning_enabled: true,
          summary: 'The assistant is still gathering outcome data.',
          highlights: [],
          message_insights: [],
          priority_insights: [],
          auto_mode_insights: [],
          sample_count: 0,
          updated_at: null,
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
        return Promise.resolve({ id: 'session-fresh', route: '/workspace', entity_context: {}, messages: [] });
      }
      return Promise.reject(new Error(`unexpected send ${path}`));
    });

    window.localStorage.setItem('assistant-session-id', 'session-1');

    const user = userEvent.setup();
    render(<AssistantShell />);

    await user.click(screen.getByRole('button', { name: /assistant/i }));
    expect(await screen.findByText('Existing popup history')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'New Chat' }));

    await waitFor(() => expect(screen.queryByText('Existing popup history')).not.toBeInTheDocument());
    expect(window.localStorage.getItem('assistant-session-id')).toBe('session-fresh');
  });
});

