import '@testing-library/jest-dom';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';

import CommandCenterPage from './CommandCenterPage';
import { useCommandCenter } from '@/hooks/useCommandCenter';

const push = jest.fn();

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push }),
}));

jest.mock('@/hooks/useCommandCenter', () => ({
  useCommandCenter: jest.fn(),
}));

const fetchJson = jest.fn();
const sendJson = jest.fn();

jest.mock('@/lib/api', () => ({
  fetchJson: (...args: unknown[]) => fetchJson(...args),
  sendJson: (...args: unknown[]) => sendJson(...args),
  updateJson: jest.fn(),
}));

jest.mock('@/lib/commandCenterThreads', () => ({
  loadPinnedThreads: jest.fn(() => []),
  loadThreadLabels: jest.fn(() => ({})),
  togglePinnedThread: jest.fn(() => []),
}));

jest.mock('./ThreadList', () => () => <div data-testid="thread-list">threads</div>);
jest.mock('./ChatMessageList', () => ({ messages }: { messages: unknown[] }) => <div data-testid="message-list">{messages.length}</div>);
jest.mock('./ChatComposer', () => () => <div data-testid="composer">composer</div>);
jest.mock('./ContextBar', () => ({ pills }: { pills: unknown[] }) => <div data-testid="context-bar">{pills.length}</div>);
jest.mock('./IntelligenceDrawer', () => ({
  __esModule: true,
  default: ({
    learningLoading,
    learningInsights,
  }: {
    learningLoading?: boolean;
    learningInsights?: { summary?: string | null } | null;
  }) => (
    <div data-testid="brief-panel">
      <div data-testid="brief-learning-status">{learningLoading ? 'loading' : 'idle'}</div>
      <div data-testid="brief-learning-summary">{learningInsights?.summary ?? 'none'}</div>
    </div>
  ),
}));
jest.mock('./CommandCenterHeader', () => ({ onOpenSession, onOpenBrief }: { onOpenSession: () => void; onOpenBrief: () => void }) => (
  <div data-testid="command-header">
    <button type="button" onClick={onOpenBrief}>Open Brief</button>
    <button type="button" onClick={onOpenSession}>Open Session</button>
  </div>
));

const mockedUseCommandCenter = useCommandCenter as jest.MockedFunction<typeof useCommandCenter>;
const savePreferences = jest.fn().mockResolvedValue(undefined);

async function openBriefPanel() {
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: 'Open Brief' }));
    await Promise.resolve();
    await Promise.resolve();
  });
}

function buildCommandCenterValue(): ReturnType<typeof useCommandCenter> {
  return {
    session: {
      id: 'session-1',
      title: 'Client thread',
      route: '/command-center',
      entity_context: {},
      summary: null,
      created_at: '2026-03-31T09:00:00.000Z',
      updated_at: '2026-03-31T10:00:00.000Z',
      attachments: [],
      messages: [],
    },
    sessions: [
      {
        id: 'session-1',
        title: 'Client thread',
        route: '/command-center',
        summary: 'Summary',
        created_at: '2026-03-31T09:00:00.000Z',
        updated_at: '2026-03-31T10:00:00.000Z',
      },
    ],
    messages: [{ id: 'assistant-1' } as any],
    providerStatus: {
      selected_provider: 'ollama',
      selected_model: 'glm-4.7-flash:latest',
      fallback_provider: 'ollama',
      providers: [
        {
          id: 'ollama',
          label: 'Ollama',
          configured: true,
          healthy: true,
          selected: true,
          model: 'glm-4.7-flash:latest',
          capabilities: {
            supports_streaming: true,
            supports_json_mode: true,
            supports_native_tool_calling: false,
          },
        },
      ],
    },
    preferences: {
      preferred_provider: 'ollama',
      preferred_model: 'glm-4.7-flash:latest',
      assistant_name: 'Ziza',
      tone_style: 'warm',
      confirm_high_risk_actions: true,
      assistant_auto_mode: 'assist',
      learning_enabled: true,
    },
    composerValue: '',
    setComposerValue: jest.fn(),
    attachments: [],
    addDraftAttachments: jest.fn(),
    removeDraftAttachment: jest.fn(),
    loading: false,
    uploading: false,
    streamingMessageId: null,
    error: null,
    messagesRef: { current: null },
    suggestedPrompts: [],
    startNewChat: jest.fn(),
    openSession: jest.fn(),
    renameSession: jest.fn(),
    removeSession: jest.fn(),
    savePreferences,
    confirmAction: jest.fn(),
    decideAgentRun: jest.fn(),
    updateAction: jest.fn(),
    cancelAction: jest.fn(),
    sendMessage: jest.fn(),
    stopMessage: jest.fn(),
    runAttachmentAction: jest.fn(),
    promptTemplates: [{ id: 't1', label: 'Buyer Follow-Up', prompt: 'Draft a buyer follow-up' }],
    leadMemory: {
      id: 7,
      name: 'Amber Farooqui',
      source: 'Website',
      stage: 'active_search',
      heat_score: 84,
      created_at: '2026-03-28T08:00:00.000Z',
      unread_count: 0,
      preferences: ['yard'],
      tags: [],
      score_details: { category: 'hot', value: 84, reason: 'Responsive' },
      qualification_summary: {
        budget: 1700000,
        timeline: '30 days',
        motivation: 'Move-up',
        financing_status: 'Pre-approved',
        location_preference: ['Fremont'],
        property_type_interest: 'Single family',
        readiness: 'High',
      },
      next_best_action: 'Send pricing recap',
      ai_summary: 'Lead is ready for a targeted follow-up.',
      next_best_actions: [],
      follow_up_sequence: {
        template: 'Default',
        status: 'active',
        current_step: 'Reply',
        current_step_index: 0,
      } as any,
      appointment_intent: { status: 'open' } as any,
      conversation_messages: [],
      interactions: [],
      crm_notes: [],
      recommendations: [],
      followup_drafts: [],
    } as any,
    proactiveRecommendations: [],
    proactiveRecommendationsError: null,
    refreshProactiveRecommendations: jest.fn().mockResolvedValue(undefined),
    pushMessage: jest.fn(),
    pushMessages: jest.fn(),
  };
}

describe('CommandCenterPage', () => {
  beforeEach(() => {
    fetchJson.mockReset();
    sendJson.mockReset();
    push.mockReset();
    fetchJson.mockImplementation((path: string) => {
      if (path === '/assistant/providers/models?provider=ollama') {
        return Promise.resolve({
          provider: 'ollama',
          models: ['glm-4.7-flash:latest', 'gemma4:31b-xl-q8_0', 'qwen3:14b'],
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
      return Promise.reject(new Error(`unexpected fetch ${path}`));
    });
    sendJson.mockImplementation((path: string) => {
      if (path === '/assistant/learning/reset') {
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
      return Promise.reject(new Error(`unexpected send ${path}`));
    });
    savePreferences.mockClear();
    mockedUseCommandCenter.mockReturnValue(buildCommandCenterValue());
  });

  it('keeps the transcript visually primary and opens context on demand', async () => {
    render(<CommandCenterPage />);

    const transcriptRegion = screen.getByRole('region', { name: 'Transcript panel' });
    const composerRegion = screen.getByRole('region', { name: 'Composer dock' });
    const messageList = screen.getByTestId('message-list');
    const composer = screen.getByTestId('composer');

    expect(transcriptRegion.compareDocumentPosition(composerRegion) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(messageList.compareDocumentPosition(composer) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.queryByTestId('brief-panel')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Starters/i })).not.toBeInTheDocument();
    expect(fetchJson).not.toHaveBeenCalledWith('/assistant/learning/insights');

    await openBriefPanel();
    expect(screen.getByRole('button', { name: 'Overview' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByTestId('brief-panel')).toBeInTheDocument();
    await waitFor(() => {
      expect(fetchJson).toHaveBeenCalledWith('/assistant/learning/insights');
      expect(screen.getByTestId('brief-learning-status')).toHaveTextContent('idle');
      expect(screen.getByTestId('brief-learning-summary')).toHaveTextContent('The assistant is still gathering outcome data.');
    });
  });

  it('switches to Lead and Session tabs and saves session preferences from the context drawer', async () => {
    render(<CommandCenterPage />);

    await openBriefPanel();
    await waitFor(() => expect(screen.getByTestId('brief-learning-status')).toHaveTextContent('idle'));
    fireEvent.click(screen.getByRole('button', { name: 'Lead' }));
    expect(screen.getAllByText('Amber Farooqui').length).toBeGreaterThan(0);
    expect(screen.getByText('Send pricing recap')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Settings' }));
    await waitFor(() => expect(fetchJson).toHaveBeenCalledWith('/assistant/providers/models?provider=ollama'));
    expect(screen.getByLabelText('Learning loop enabled')).toBeInTheDocument();
    expect(screen.getByLabelText('Model')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Reset learning' })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Model'), { target: { value: 'gemma4:31b-xl-q8_0' } });
    fireEvent.change(screen.getByDisplayValue('Ziza'), { target: { value: 'Intero Agent' } });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Save settings' }));
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(savePreferences).toHaveBeenCalledWith(
      expect.objectContaining({ assistant_name: 'Intero Agent', preferred_model: 'gemma4:31b-xl-q8_0' }),
    );
  });

  it('shows a retryable recommendation rail error in the brief tab', async () => {
    const refreshProactiveRecommendations = jest.fn().mockResolvedValue(undefined);
    mockedUseCommandCenter.mockReturnValue({
      ...buildCommandCenterValue(),
      proactiveRecommendationsError: 'Recommendation service timed out',
      refreshProactiveRecommendations,
    } as ReturnType<typeof useCommandCenter>);

    render(<CommandCenterPage />);

    await openBriefPanel();
    await waitFor(() => expect(screen.getByTestId('brief-learning-status')).toHaveTextContent('idle'));
    expect(screen.getByText('Recommendations need attention')).toBeInTheDocument();
    expect(screen.getByText('Recommendation service timed out')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(refreshProactiveRecommendations).toHaveBeenCalled();
  });
});

