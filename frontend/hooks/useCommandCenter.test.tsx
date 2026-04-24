import '@testing-library/jest-dom';
import { act, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react';
import { useEffect } from 'react';

import { useCommandCenter } from './useCommandCenter';
import { createDraftAttachment } from '@/lib/commandCenter';
import type { AgentRun, AssistantActionCard, AssistantSession, AssistantTranscriptMessage } from '@/types/dashboard';

const fetchJson = jest.fn();
const sendJson = jest.fn();
const updateJson = jest.fn();
const sendFormData = jest.fn();
const streamJsonEvents = jest.fn();
let consoleLogSpy: jest.SpyInstance;

jest.mock('@/lib/api', () => ({
  fetchJson: (...args: unknown[]) => fetchJson(...args),
  sendJson: (...args: unknown[]) => sendJson(...args),
  updateJson: (...args: unknown[]) => updateJson(...args),
  sendFormData: (...args: unknown[]) => sendFormData(...args),
  streamJsonEvents: (...args: unknown[]) => streamJsonEvents(...args),
}));

jest.mock('@/lib/assistantPageContext', () => ({
  captureAssistantContext: jest.fn(() => ({ route: '/command-center' })),
}));

jest.mock('@/lib/assistantContext', () => ({
  consumePendingAssistantContext: jest.fn(() => null),
  persistPendingAssistantContext: jest.fn(),
}));

jest.mock('@/lib/assistantProvider', () => ({
  normalizeAssistantPreferences: jest.fn((value) => value),
  normalizeAssistantProviderStatus: jest.fn((value) => value),
}));

jest.mock('@/lib/commandCenter', () => ({
  createDraftAttachment: jest.fn(),
  describeCommandCenterUploadError: jest.fn((fileName: string, error: Error) => `${fileName} could not be uploaded: ${error.message}`),
}));

function buildSession(): AssistantSession {
  return {
    id: 'session-1',
    title: 'Command center',
    route: '/command-center',
    entity_context: { route: '/command-center' },
    summary: null,
    active_run_id: null,
    active_run_status: null,
    created_at: '2026-04-03T10:00:00.000Z',
    updated_at: '2026-04-03T10:00:00.000Z',
    attachments: [],
    messages: [],
  };
}

function buildAction(): AssistantActionCard {
  return {
    id: 'action-1',
    tool_name: 'sendLeadMessage',
    title: 'Stage outbound follow-up',
    description: 'Review before sending.',
    status: 'pending_confirmation',
    requires_confirmation: true,
    result_payload: {
      channel: 'sms',
      body: 'Following up.',
    },
  };
}

function buildRun(): AgentRun {
  return {
    id: 'run-1',
    session_id: 'session-1',
    status: 'awaiting_approval',
    mode: 'assist',
    goal: {
      type: 'handle_lead',
      goal: 'Handle this lead',
    },
    context: {},
    plan: {
      summary: 'Review the lead and stage follow-up.',
      success_criteria: [],
      steps: [],
    },
    state: {
      status: 'awaiting_approval',
      current_step_index: 0,
      waiting_on: 'Stage outbound follow-up',
      last_error: null,
    },
    steps: [],
    summary: null,
    pending_decision: {
      target_step_id: 'step-1',
      title: 'Stage outbound follow-up',
    },
    created_at: '2026-04-03T10:00:00.000Z',
    updated_at: '2026-04-03T10:00:00.000Z',
    completed_at: null,
  };
}

function CommandCenterHarness({ onValue }: { onValue: (value: ReturnType<typeof useCommandCenter>) => void }) {
  const value = useCommandCenter();

  useEffect(() => {
    onValue(value);
  }, [onValue, value]);

  return <div data-testid="transcript-scroller" ref={value.messagesRef} />;
}

function attachScrollMetrics(
  element: HTMLDivElement,
  options?: {
    scrollTop?: number;
    scrollHeight?: number;
    clientHeight?: number;
  },
) {
  let currentScrollTop = options?.scrollTop ?? 0;
  let currentScrollHeight = options?.scrollHeight ?? 1200;
  let currentClientHeight = options?.clientHeight ?? 320;

  Object.defineProperty(element, 'scrollTop', {
    configurable: true,
    get: () => currentScrollTop,
    set: (value: number) => {
      currentScrollTop = value;
    },
  });
  Object.defineProperty(element, 'scrollHeight', {
    configurable: true,
    get: () => currentScrollHeight,
  });
  Object.defineProperty(element, 'clientHeight', {
    configurable: true,
    get: () => currentClientHeight,
  });

  return {
    readScrollTop: () => currentScrollTop,
    setScrollTop: (value: number) => {
      currentScrollTop = value;
    },
    setScrollHeight: (value: number) => {
      currentScrollHeight = value;
    },
    setClientHeight: (value: number) => {
      currentClientHeight = value;
    },
  };
}

describe('useCommandCenter failure visibility', () => {
  beforeEach(() => {
    consoleLogSpy = jest.spyOn(console, 'log').mockImplementation(() => {});
    fetchJson.mockReset();
    sendJson.mockReset();
    updateJson.mockReset();
    sendFormData.mockReset();
    streamJsonEvents.mockReset();
    (createDraftAttachment as jest.MockedFunction<typeof createDraftAttachment>).mockReset();
    window.localStorage.clear();

    fetchJson.mockImplementation((path: string) => {
      if (path === '/assistant/providers/status') {
        return Promise.resolve({
          selected_provider: 'ollama',
          selected_model: 'glm-4.7-flash:latest',
          providers: [],
        });
      }
      if (path === '/assistant/sessions') {
        return Promise.resolve([]);
      }
      if (path === '/assistant/preferences') {
        return Promise.resolve({
          preferred_provider: 'ollama',
          preferred_model: 'glm-4.7-flash:latest',
          assistant_name: 'Ziza',
          tone_style: 'direct',
          confirm_high_risk_actions: true,
          assistant_auto_mode: 'assist',
          learning_enabled: true,
        });
      }
      if (path.startsWith('/proactive/recommendations?')) {
        return Promise.resolve([]);
      }
      if (path === '/assistant/sessions/session-1') {
        return Promise.resolve(buildSession());
      }
      throw new Error(`unexpected fetch ${path}`);
    });

    sendJson.mockImplementation((path: string) => {
      if (path === '/assistant/sessions') {
        return Promise.resolve(buildSession());
      }
      throw new Error(`unexpected send ${path}`);
    });
  });

  afterEach(() => {
    consoleLogSpy.mockRestore();
  });

  it('adds a durable transcript artifact when approval confirmation fails', async () => {
    const action = buildAction();
    sendJson.mockImplementation((path: string) => {
      if (path === '/assistant/sessions') {
        return Promise.resolve(buildSession());
      }
      if (path === '/assistant/sessions/session-1/actions/action-1/confirm') {
        return Promise.reject(new Error('Approval backend unavailable'));
      }
      throw new Error(`unexpected send ${path}`);
    });

    const { result } = renderHook(() => useCommandCenter());

    await waitFor(() => expect(result.current.session?.id).toBe('session-1'));

    act(() => {
      result.current.pushMessage({
        id: 'assistant-1',
        role: 'assistant',
        content: 'Approval is waiting.',
        suggested_prompts: [],
        actions: [action],
        attachments: [],
        created_at: new Date().toISOString(),
      } as AssistantTranscriptMessage);
    });

    let confirmError: unknown = null;
    await act(async () => {
      try {
        await result.current.confirmAction(action);
      } catch (error) {
        confirmError = error as Error;
      }
    });

    expect((confirmError as Error | null)?.message).toBe('Approval backend unavailable');

    await waitFor(() => {
      expect(result.current.messages.some((message) => message.content.includes('Approval confirmation failed for "Stage outbound follow-up": Approval backend unavailable'))).toBe(true);
    });
  });

  it('sends plain action updates when confirming approval', async () => {
    const action = buildAction();
    sendJson.mockImplementation((path: string, body?: unknown) => {
      if (path === '/assistant/sessions') {
        return Promise.resolve(buildSession());
      }
      if (path === '/assistant/sessions/session-1/actions/action-1/confirm') {
        expect(body).toEqual({ updates: action.result_payload });
        return Promise.resolve({
          ...action,
          status: 'completed',
        });
      }
      throw new Error(`unexpected send ${path}`);
    });

    const { result } = renderHook(() => useCommandCenter());

    await waitFor(() => expect(result.current.session?.id).toBe('session-1'));

    act(() => {
      result.current.pushMessage({
        id: 'assistant-1',
        role: 'assistant',
        content: 'Approval is waiting.',
        suggested_prompts: [],
        actions: [action],
        attachments: [],
        created_at: new Date().toISOString(),
      } as AssistantTranscriptMessage);
    });

    await act(async () => {
      await result.current.confirmAction(action);
    });

    expect(sendJson).toHaveBeenCalledWith(
      '/assistant/sessions/session-1/actions/action-1/confirm',
      { updates: action.result_payload },
    );
  });

  it('persists edited pending action previews to backend state', async () => {
    const action = buildAction();
    const updatedAction = {
      ...action,
      result_payload: {
        ...action.result_payload,
        preview: {
          channel: 'sms',
          body: 'Revised follow-up.',
        },
      },
    };
    const sessionWithUpdatedAction = {
      ...buildSession(),
      messages: [{
        id: 'assistant-1',
        role: 'assistant',
        content: 'Approval is waiting.',
        suggested_prompts: [],
        actions: [updatedAction],
        attachments: [],
        created_at: new Date().toISOString(),
      }],
    };
    fetchJson.mockImplementation((path: string) => {
      if (path === '/assistant/providers/status') {
        return Promise.resolve({
          selected_provider: 'ollama',
          selected_model: 'glm-4.7-flash:latest',
          providers: [],
        });
      }
      if (path === '/assistant/sessions') {
        return Promise.resolve([]);
      }
      if (path === '/assistant/preferences') {
        return Promise.resolve({
          preferred_provider: 'ollama',
          preferred_model: 'glm-4.7-flash:latest',
          assistant_name: 'Ziza',
          tone_style: 'direct',
          confirm_high_risk_actions: true,
          assistant_auto_mode: 'assist',
          learning_enabled: true,
        });
      }
      if (path.startsWith('/proactive/recommendations?')) {
        return Promise.resolve([]);
      }
      if (path === '/assistant/sessions/session-1') {
        return Promise.resolve(sessionWithUpdatedAction);
      }
      throw new Error(`unexpected fetch ${path}`);
    });
    updateJson.mockImplementation((path: string, body: { updates: Record<string, unknown> }) => {
      if (path === '/assistant/sessions/session-1/actions/action-1') {
        expect(body.updates.body).toBe('Revised follow-up.');
        return Promise.resolve(updatedAction);
      }
      throw new Error(`unexpected update ${path}`);
    });

    const { result } = renderHook(() => useCommandCenter());
    await waitFor(() => expect(result.current.session?.id).toBe('session-1'));

    act(() => {
      result.current.pushMessage({
        id: 'assistant-1',
        role: 'assistant',
        content: 'Approval is waiting.',
        suggested_prompts: [],
        actions: [action],
        attachments: [],
        created_at: new Date().toISOString(),
      } as AssistantTranscriptMessage);
    });

    await act(async () => {
      await result.current.updateAction(action, { body: 'Revised follow-up.' });
    });

    expect(updateJson).toHaveBeenCalledWith('/assistant/sessions/session-1/actions/action-1', { updates: { body: 'Revised follow-up.' } });
    await waitFor(() => {
      const updatedAction = result.current.messages[0]?.actions[0];
      const preview = updatedAction?.result_payload?.preview as { body?: string } | undefined;
      expect(preview?.body).toBe('Revised follow-up.');
    });
  });

  it('removes pending action state when a staged action is canceled', async () => {
    const action = buildAction();
    fetchJson.mockImplementation((path: string, init?: RequestInit) => {
      if (path === '/assistant/providers/status') {
        return Promise.resolve({
          selected_provider: 'ollama',
          selected_model: 'glm-4.7-flash:latest',
          providers: [],
        });
      }
      if (path === '/assistant/sessions') {
        return Promise.resolve([]);
      }
      if (path === '/assistant/preferences') {
        return Promise.resolve({
          preferred_provider: 'ollama',
          preferred_model: 'glm-4.7-flash:latest',
          assistant_name: 'Ziza',
          tone_style: 'direct',
          confirm_high_risk_actions: true,
          assistant_auto_mode: 'assist',
          learning_enabled: true,
        });
      }
      if (path.startsWith('/proactive/recommendations?')) {
        return Promise.resolve([]);
      }
      if (path === '/assistant/sessions/session-1') {
        return Promise.resolve({
          ...buildSession(),
          messages: [{
            id: 'assistant-1',
            role: 'assistant',
            content: 'Approval is waiting.',
            suggested_prompts: [],
            actions: [],
            attachments: [],
            created_at: new Date().toISOString(),
          }],
        });
      }
      if (path === '/assistant/sessions/session-1/actions/action-1' && init?.method === 'DELETE') {
        return Promise.resolve({ ok: true });
      }
      throw new Error(`unexpected fetch ${path}`);
    });

    const { result } = renderHook(() => useCommandCenter());
    await waitFor(() => expect(result.current.session?.id).toBe('session-1'));

    act(() => {
      result.current.pushMessage({
        id: 'assistant-1',
        role: 'assistant',
        content: 'Approval is waiting.',
        suggested_prompts: [],
        actions: [action],
        attachments: [],
        created_at: new Date().toISOString(),
      } as AssistantTranscriptMessage);
    });

    await act(async () => {
      await result.current.cancelAction(action);
    });

    expect(fetchJson).toHaveBeenCalledWith('/assistant/sessions/session-1/actions/action-1', { method: 'DELETE' });
    await waitFor(() => {
      expect(result.current.messages[0]?.actions).toEqual([]);
    });
  });

  it('adds a durable transcript artifact when a run decision fails', async () => {
    const run = buildRun();
    sendJson.mockImplementation((path: string) => {
      if (path === '/assistant/sessions') {
        return Promise.resolve(buildSession());
      }
      if (path === '/assistant/sessions/session-1/runs/run-1/decision') {
        return Promise.reject(new Error('Run decision could not be applied'));
      }
      throw new Error(`unexpected send ${path}`);
    });

    const { result } = renderHook(() => useCommandCenter());

    await waitFor(() => expect(result.current.session?.id).toBe('session-1'));

    act(() => {
      result.current.pushMessage({
        id: 'assistant-run',
        role: 'assistant',
        content: 'Run paused for approval.',
        suggested_prompts: [],
        actions: [],
        attachments: [],
        agent_run: run,
        created_at: new Date().toISOString(),
      } as AssistantTranscriptMessage);
    });

    let decisionError: unknown = null;
    await act(async () => {
      try {
        await result.current.decideAgentRun('run-1', 'confirm', { targetStepId: 'step-1' });
      } catch (error) {
        decisionError = error as Error;
      }
    });

    expect((decisionError as Error | null)?.message).toBe('Run decision could not be applied');

    await waitFor(() => {
      expect(result.current.messages.some((message) => message.content.includes('Run decision "confirm" failed: Run decision could not be applied'))).toBe(true);
    });
  });

  it('keeps a failed stream artifact in the transcript instead of removing it', async () => {
    streamJsonEvents.mockImplementation(async (_path: string, _body: unknown, handlers: { onStatus?: (payload: { text?: string }) => void }) => {
      handlers.onStatus?.({ text: 'Planning agent run...' });
      throw new Error('Stream connection dropped');
    });

    const { result } = renderHook(() => useCommandCenter());

    await waitFor(() => expect(result.current.session?.id).toBe('session-1'));

    await act(async () => {
      await result.current.sendMessage('Review this lead');
    });

    const failedMessage = result.current.messages.find((message) => message.role === 'assistant');
    expect(failedMessage).toBeDefined();
    expect(failedMessage?.status_text).toBe('failed');
    expect(failedMessage?.content).toContain('Assistant run failed: Stream connection dropped');
  });

  it('does not log chat payloads or streamed content to the browser console', async () => {
    streamJsonEvents.mockImplementation(async (_path: string, _body: unknown, handlers: {
      onStatus?: (payload: { text?: string }) => void;
      onDelta?: (payload: { content?: string }) => void;
      onComplete?: (payload: AssistantTranscriptMessage) => void;
    }) => {
      handlers.onStatus?.({ text: 'Reviewing private client details...' });
      handlers.onDelta?.({ content: 'Confidential client strategy.' });
      handlers.onComplete?.({
        id: 'assistant-final',
        role: 'assistant',
        content: 'Confidential client strategy.',
        suggested_prompts: [],
        actions: [],
        attachments: [],
        created_at: new Date().toISOString(),
      } as AssistantTranscriptMessage);
    });

    const { result } = renderHook(() => useCommandCenter());

    await waitFor(() => expect(result.current.session?.id).toBe('session-1'));

    await act(async () => {
      await result.current.sendMessage('Review the private lead strategy.');
    });

    expect(streamJsonEvents).toHaveBeenCalledTimes(1);
    expect(consoleLogSpy).not.toHaveBeenCalled();
  });

  it('cancels the active stream cleanly when stopMessage is triggered', async () => {
    streamJsonEvents.mockImplementation(
      async (
        _path: string,
        _body: unknown,
        handlers: { onStatus?: (payload: { text?: string }) => void },
        options?: { signal?: AbortSignal },
      ) =>
        new Promise<void>((_resolve, reject) => {
          handlers.onStatus?.({ text: 'Ziza is thinking...' });
          options?.signal?.addEventListener('abort', () => {
            const error = new Error('The operation was aborted.');
            (error as Error & { name: string }).name = 'AbortError';
            reject(error);
          });
        }),
    );

    sendJson.mockImplementation((path: string) => {
      if (path === '/assistant/sessions') {
        return Promise.resolve(buildSession());
      }
      if (path === '/assistant/sessions/session-1/messages/cancel') {
        return Promise.resolve({ ok: true, cancelled: true });
      }
      throw new Error(`unexpected send ${path}`);
    });

    const { result } = renderHook(() => useCommandCenter());

    await waitFor(() => expect(result.current.session?.id).toBe('session-1'));

    let sendPromise: Promise<void> | undefined;
    act(() => {
      sendPromise = result.current.sendMessage('Give me the latest update');
    });

    await waitFor(() => expect(result.current.streamingMessageId).not.toBeNull());

    await act(async () => {
      await result.current.stopMessage();
    });

    await act(async () => {
      await sendPromise;
    });

    expect(sendJson).toHaveBeenCalledWith('/assistant/sessions/session-1/messages/cancel', {});

    const stoppedMessage = result.current.messages.find((message) => message.role === 'assistant');
    expect(stoppedMessage).toBeDefined();
    expect(stoppedMessage?.status_text).toBe('stopped');
    expect(stoppedMessage?.content).toContain('Generation stopped');
    expect(result.current.streamingMessageId).toBeNull();
  });

  it('clears unsent composer drafts and attachments when switching sessions', async () => {
    const mockedCreateDraftAttachment = createDraftAttachment as jest.MockedFunction<typeof createDraftAttachment>;
    const photoFile = new File(['img'], 'front.jpg', { type: 'image/jpeg' });
    mockedCreateDraftAttachment.mockReturnValue({
      id: 'draft-1',
      file: photoFile,
      kind: 'image',
      source: 'upload',
      status: 'queued',
    } as any);

    fetchJson.mockImplementation((path: string) => {
      if (path === '/assistant/providers/status') {
        return Promise.resolve({
          selected_provider: 'ollama',
          selected_model: 'glm-4.7-flash:latest',
          providers: [],
        });
      }
      if (path === '/assistant/sessions') {
        return Promise.resolve([{ ...buildSession(), id: 'session-2', messages: [] }]);
      }
      if (path === '/assistant/preferences') {
        return Promise.resolve({
          preferred_provider: 'ollama',
          preferred_model: 'glm-4.7-flash:latest',
          assistant_name: 'Ziza',
          tone_style: 'direct',
          confirm_high_risk_actions: true,
          assistant_auto_mode: 'assist',
          learning_enabled: true,
        });
      }
      if (path.startsWith('/proactive/recommendations?')) {
        return Promise.resolve([]);
      }
      if (path === '/assistant/sessions/session-1') {
        return Promise.resolve(buildSession());
      }
      if (path === '/assistant/sessions/session-2') {
        return Promise.resolve({ ...buildSession(), id: 'session-2', title: 'Other session' });
      }
      throw new Error(`unexpected fetch ${path}`);
    });

    const { result } = renderHook(() => useCommandCenter());
    await waitFor(() => expect(result.current.session?.id).toBe('session-1'));

    act(() => {
      result.current.setComposerValue('Unsent draft');
      result.current.addDraftAttachments([photoFile]);
    });

    expect(result.current.composerValue).toBe('Unsent draft');
    expect(result.current.attachments).toHaveLength(1);

    await act(async () => {
      await result.current.openSession('session-2');
    });

    expect(result.current.composerValue).toBe('');
    expect(result.current.attachments).toEqual([]);
    expect(result.current.session?.id).toBe('session-2');
  });

  it('refreshes provider status when the window regains focus', async () => {
    let providerStatusCalls = 0;

    fetchJson.mockImplementation((path: string) => {
      if (path === '/assistant/providers/status') {
        providerStatusCalls += 1;
        return Promise.resolve({
          selected_provider: 'ollama',
          selected_model: providerStatusCalls === 1 ? 'glm-4.7-flash:latest' : 'gemma4:31b-xl-q8_0',
          providers: [],
        });
      }
      if (path === '/assistant/sessions') {
        return Promise.resolve([]);
      }
      if (path === '/assistant/preferences') {
        return Promise.resolve({
          preferred_provider: 'ollama',
          preferred_model: 'glm-4.7-flash:latest',
          assistant_name: 'Ziza',
          tone_style: 'direct',
          confirm_high_risk_actions: true,
          assistant_auto_mode: 'assist',
          learning_enabled: true,
        });
      }
      if (path.startsWith('/proactive/recommendations?')) {
        return Promise.resolve([]);
      }
      if (path === '/assistant/sessions/session-1') {
        return Promise.resolve(buildSession());
      }
      throw new Error(`unexpected fetch ${path}`);
    });

    const { result } = renderHook(() => useCommandCenter());

    await waitFor(() => expect(result.current.providerStatus?.selected_model).toBe('glm-4.7-flash:latest'));

    await act(async () => {
      window.dispatchEvent(new Event('focus'));
    });

    await waitFor(() => expect(result.current.providerStatus?.selected_model).toBe('gemma4:31b-xl-q8_0'));
  });

  it('persists slash-named ollama model selections when saving settings', async () => {
    const savedModel = 'hf.co/unsloth/gemma-4-E4B-it-GGUF:Q4_K_M';
    let preferredModel = 'glm-4.7-flash:latest';

    fetchJson.mockImplementation((path: string, init?: RequestInit) => {
      if (path === '/assistant/providers/status') {
        return Promise.resolve({
          selected_provider: 'ollama',
          selected_model: preferredModel,
          providers: [],
        });
      }
      if (path === '/assistant/sessions') {
        return Promise.resolve([]);
      }
      if (path === '/assistant/preferences' && init?.method === 'PUT') {
        const body = JSON.parse(String(init.body || '{}'));
        preferredModel = body.preferred_model;
        return Promise.resolve({
          preferred_provider: 'ollama',
          preferred_model: preferredModel,
          assistant_name: body.assistant_name || 'Ziza',
          tone_style: body.tone_style || 'direct',
          confirm_high_risk_actions: body.confirm_high_risk_actions ?? true,
          assistant_auto_mode: body.assistant_auto_mode || 'assist',
          learning_enabled: body.learning_enabled ?? true,
        });
      }
      if (path === '/assistant/preferences') {
        return Promise.resolve({
          preferred_provider: 'ollama',
          preferred_model: preferredModel,
          assistant_name: 'Ziza',
          tone_style: 'direct',
          confirm_high_risk_actions: true,
          assistant_auto_mode: 'assist',
          learning_enabled: true,
        });
      }
      if (path.startsWith('/proactive/recommendations?')) {
        return Promise.resolve([]);
      }
      if (path === '/assistant/sessions/session-1') {
        return Promise.resolve(buildSession());
      }
      throw new Error(`unexpected fetch ${path}`);
    });

    const { result } = renderHook(() => useCommandCenter());

    await waitFor(() => expect(result.current.preferences?.preferred_model).toBe('glm-4.7-flash:latest'));

    await act(async () => {
      await result.current.savePreferences({
        preferred_provider: 'ollama',
        preferred_model: savedModel,
        preferred_ollama_model: null,
        assistant_name: 'Ziza',
        tone_style: 'direct',
        confirm_high_risk_actions: true,
        assistant_auto_mode: 'assist',
        learning_enabled: true,
      });
    });

    await waitFor(() => expect(result.current.preferences?.preferred_model).toBe(savedModel));
    await waitFor(() => expect(result.current.providerStatus?.selected_model).toBe(savedModel));
  });

  it('does not re-upload attachments that already succeeded when retrying a mixed upload batch', async () => {
    const mockedCreateDraftAttachment = createDraftAttachment as jest.MockedFunction<typeof createDraftAttachment>;
    const contractFile = new File(['pdf'], 'contract.pdf', { type: 'application/pdf' });
    const photoFile = new File(['img'], 'front.jpg', { type: 'image/jpeg' });

    mockedCreateDraftAttachment
      .mockReturnValueOnce({
        id: 'draft-1',
        file: contractFile,
        kind: 'pdf',
        source: 'upload',
        status: 'queued',
      } as any)
      .mockReturnValueOnce({
        id: 'draft-2',
        file: photoFile,
        kind: 'image',
        source: 'upload',
        status: 'queued',
      } as any);

    sendFormData
      .mockResolvedValueOnce({
        attachment: {
          id: 'remote-1',
          file_name: 'contract.pdf',
          original_filename: 'contract.pdf',
          kind: 'pdf',
          size_bytes: 7,
          content_type: 'application/pdf',
          url: '/api/files/contract.pdf',
        },
      })
      .mockRejectedValueOnce(new Error('Temporary upload failure'))
      .mockResolvedValueOnce({
        attachment: {
          id: 'remote-2',
          file_name: 'front.jpg',
          original_filename: 'front.jpg',
          kind: 'image',
          size_bytes: 7,
          content_type: 'image/jpeg',
          url: '/api/files/front.jpg',
        },
      });

    streamJsonEvents.mockImplementation(async (_path: string, body: { attachment_ids?: string[] }, handlers: { onComplete?: (payload: AssistantTranscriptMessage) => void }) => {
      expect(body.attachment_ids).toEqual(['remote-1', 'remote-2']);
      handlers.onComplete?.({
        id: 'assistant-final',
        role: 'assistant',
        content: 'Review complete.',
        suggested_prompts: [],
        actions: [],
        attachments: [],
        created_at: new Date().toISOString(),
      } as AssistantTranscriptMessage);
    });

    const { result } = renderHook(() => useCommandCenter());

    await waitFor(() => expect(result.current.session?.id).toBe('session-1'));

    act(() => {
      result.current.addDraftAttachments([contractFile, photoFile]);
    });

    await act(async () => {
      await result.current.sendMessage('Review these files');
    });

    expect(result.current.error).toBe('front.jpg could not be uploaded: Temporary upload failure');
    expect(sendFormData).toHaveBeenCalledTimes(2);
    expect(result.current.attachments).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ id: 'draft-1', status: 'uploaded' }),
        expect.objectContaining({ id: 'draft-2', status: 'error' }),
      ]),
    );

    await act(async () => {
      await result.current.sendMessage('Review these files');
    });

    expect(sendFormData).toHaveBeenCalledTimes(3);
    expect(result.current.attachments).toEqual([]);
  });

  it('deduplicates rapid repeated sendMessage invocations before optimistic state is created twice', async () => {
    const finalSession = {
      ...buildSession(),
      messages: [
        {
          id: 'user-final',
          role: 'user',
          content: 'Review this lead',
          suggested_prompts: [],
          actions: [],
          attachments: [],
          created_at: new Date().toISOString(),
        },
        {
          id: 'assistant-final',
          role: 'assistant',
          content: 'Review complete.',
          suggested_prompts: [],
          actions: [],
          attachments: [],
          created_at: new Date().toISOString(),
        },
      ],
    };
    fetchJson.mockImplementation((path: string) => {
      if (path === '/assistant/providers/status') {
        return Promise.resolve({
          selected_provider: 'ollama',
          selected_model: 'glm-4.7-flash:latest',
          providers: [],
        });
      }
      if (path === '/assistant/sessions') {
        return Promise.resolve([]);
      }
      if (path === '/assistant/preferences') {
        return Promise.resolve({
          preferred_provider: 'ollama',
          preferred_model: 'glm-4.7-flash:latest',
          assistant_name: 'Ziza',
          tone_style: 'direct',
          confirm_high_risk_actions: true,
          assistant_auto_mode: 'assist',
          learning_enabled: true,
        });
      }
      if (path.startsWith('/proactive/recommendations?')) {
        return Promise.resolve([]);
      }
      if (path === '/assistant/sessions/session-1') {
        return Promise.resolve(finalSession);
      }
      throw new Error(`unexpected fetch ${path}`);
    });

    streamJsonEvents.mockImplementation(async (_path: string, _body: unknown, handlers: { onComplete?: (payload: AssistantTranscriptMessage) => void }) => {
      await Promise.resolve();
      handlers.onComplete?.({
        id: 'assistant-final',
        role: 'assistant',
        content: 'Review complete.',
        suggested_prompts: [],
        actions: [],
        attachments: [],
        created_at: new Date().toISOString(),
      } as AssistantTranscriptMessage);
    });

    const { result } = renderHook(() => useCommandCenter());
    await waitFor(() => expect(result.current.session?.id).toBe('session-1'));

    await act(async () => {
      const first = result.current.sendMessage('Review this lead');
      const second = result.current.sendMessage('Review this lead');
      await Promise.all([first, second]);
    });

    expect(streamJsonEvents).toHaveBeenCalledTimes(1);
    expect(result.current.messages.filter((message) => message.role === 'assistant')).toHaveLength(1);
    expect(result.current.messages.filter((message) => message.role === 'user')).toHaveLength(1);
  });

  it('reconciles duplicate run updates and final message replacement into a single assistant artifact', async () => {
    const finalRun = buildRun();
    const finalMessage = {
      id: 'assistant-final',
      role: 'assistant',
      content: 'Paused while waiting for approval.',
      suggested_prompts: [],
      actions: [],
      attachments: [],
      agent_run: finalRun,
      created_at: new Date().toISOString(),
    } as AssistantTranscriptMessage;
    const finalSession = {
      ...buildSession(),
      messages: [
        {
          id: 'user-final',
          role: 'user',
          content: 'Handle this lead',
          suggested_prompts: [],
          actions: [],
          attachments: [],
          created_at: new Date().toISOString(),
        },
        finalMessage,
      ],
    };

    fetchJson.mockImplementation((path: string) => {
      if (path === '/assistant/providers/status') {
        return Promise.resolve({
          selected_provider: 'ollama',
          selected_model: 'glm-4.7-flash:latest',
          providers: [],
        });
      }
      if (path === '/assistant/sessions') {
        return Promise.resolve([]);
      }
      if (path === '/assistant/preferences') {
        return Promise.resolve({
          preferred_provider: 'ollama',
          preferred_model: 'glm-4.7-flash:latest',
          assistant_name: 'Ziza',
          tone_style: 'direct',
          confirm_high_risk_actions: true,
          assistant_auto_mode: 'assist',
          learning_enabled: true,
        });
      }
      if (path.startsWith('/proactive/recommendations?')) {
        return Promise.resolve([]);
      }
      if (path === '/assistant/sessions/session-1') {
        return Promise.resolve(finalSession);
      }
      throw new Error(`unexpected fetch ${path}`);
    });

    streamJsonEvents.mockImplementation(async (_path: string, _body: unknown, handlers: {
      onRunUpdate?: (payload: AgentRun) => void;
      onComplete?: (payload: AssistantTranscriptMessage) => void;
    }) => {
      handlers.onRunUpdate?.(finalRun);
      handlers.onRunUpdate?.(finalRun);
      handlers.onComplete?.(finalMessage);
      handlers.onComplete?.(finalMessage);
    });

    const { result } = renderHook(() => useCommandCenter());
    await waitFor(() => expect(result.current.session?.id).toBe('session-1'));

    await act(async () => {
      await result.current.sendMessage('Handle this lead');
    });

    expect(result.current.messages.filter((message) => message.agent_run?.id === 'run-1')).toHaveLength(1);
    expect(result.current.messages.filter((message) => message.role === 'assistant')).toHaveLength(1);
  });

  it('keeps the transcript pinned to the latest message when the reader is already at the bottom', async () => {
    let currentValue: ReturnType<typeof useCommandCenter> | null = null;
    const requestAnimationFrameSpy = jest.spyOn(window, 'requestAnimationFrame').mockImplementation((callback: FrameRequestCallback) => {
      callback(0);
      return 1;
    });

    render(<CommandCenterHarness onValue={(value) => {
      currentValue = value;
    }}
    />);

    await waitFor(() => expect(currentValue?.session?.id).toBe('session-1'));

    const transcript = screen.getByTestId('transcript-scroller') as HTMLDivElement;
    const scrollMetrics = attachScrollMetrics(transcript, {
      scrollTop: 860,
      scrollHeight: 1200,
      clientHeight: 320,
    });

    act(() => {
      fireEvent.scroll(transcript);
      scrollMetrics.setScrollHeight(1480);
      currentValue?.pushMessage({
        id: 'assistant-scroll-bottom',
        role: 'assistant',
        content: 'Latest message',
        suggested_prompts: [],
        actions: [],
        attachments: [],
        created_at: new Date().toISOString(),
      } as AssistantTranscriptMessage);
    });

    await waitFor(() => expect(currentValue?.messages.some((message) => message.id === 'assistant-scroll-bottom')).toBe(true));
    expect(scrollMetrics.readScrollTop()).toBe(1480);

    requestAnimationFrameSpy.mockRestore();
  });

  it('does not snap the transcript to the latest message after the reader scrolls up', async () => {
    let currentValue: ReturnType<typeof useCommandCenter> | null = null;
    const requestAnimationFrameSpy = jest.spyOn(window, 'requestAnimationFrame').mockImplementation((callback: FrameRequestCallback) => {
      callback(0);
      return 1;
    });

    render(<CommandCenterHarness onValue={(value) => {
      currentValue = value;
    }}
    />);

    await waitFor(() => expect(currentValue?.session?.id).toBe('session-1'));

    const transcript = screen.getByTestId('transcript-scroller') as HTMLDivElement;
    const scrollMetrics = attachScrollMetrics(transcript, {
      scrollTop: 860,
      scrollHeight: 1200,
      clientHeight: 320,
    });

    act(() => {
      fireEvent.scroll(transcript);
      currentValue?.pushMessage({
        id: 'assistant-initial',
        role: 'assistant',
        content: 'Initial message',
        suggested_prompts: [],
        actions: [],
        attachments: [],
        created_at: new Date().toISOString(),
      } as AssistantTranscriptMessage);
    });

    await waitFor(() => expect(currentValue?.messages.some((message) => message.id === 'assistant-initial')).toBe(true));
    expect(scrollMetrics.readScrollTop()).toBe(1200);

    act(() => {
      scrollMetrics.setScrollTop(240);
      fireEvent.scroll(transcript);
    });

    act(() => {
      scrollMetrics.setScrollHeight(1760);
      currentValue?.pushMessage({
        id: 'assistant-follow-up',
        role: 'assistant',
        content: 'Follow-up while reading older context',
        suggested_prompts: [],
        actions: [],
        attachments: [],
        created_at: new Date().toISOString(),
      } as AssistantTranscriptMessage);
    });

    await waitFor(() => expect(currentValue?.messages.some((message) => message.id === 'assistant-follow-up')).toBe(true));
    expect(scrollMetrics.readScrollTop()).toBe(240);

    requestAnimationFrameSpy.mockRestore();
  });
});

