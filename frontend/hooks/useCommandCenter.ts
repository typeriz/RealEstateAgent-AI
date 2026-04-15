'use client';

import { useEffect, useMemo, useRef, useState } from 'react';

import { fetchJson, sendFormData, sendJson, streamJsonEvents, updateJson } from '@/lib/api';
import { captureAssistantContext } from '@/lib/assistantPageContext';
import { consumePendingAssistantContext, persistPendingAssistantContext } from '@/lib/assistantContext';
import { normalizeAssistantPreferences, normalizeAssistantProviderStatus } from '@/lib/assistantProvider';
import {
  ASSISTANT_SESSION_SYNC_EVENT,
  broadcastAssistantSessionSync,
  mergeTranscriptMessages,
  replaceTranscriptMessage,
  updateRunOnTranscriptMessage,
} from '@/lib/assistantRuntimeState';
import {
  createDraftAttachment,
  describeCommandCenterUploadError,
  type DraftAttachment,
} from '@/lib/commandCenter';
import type {
  AssistantContext,
  AgentDecisionType,
  AgentRun,
  AssistantActionCard,
  AssistantAttachment,
  AssistantPreferencePayload,
  AssistantProviderStatus,
  AssistantSession,
  AssistantSessionSummary,
  AssistantTranscriptMessage,
  LeadDetail,
  Recommendation,
} from '@/types/dashboard';

const STORAGE_KEY = 'assistant-session-id';
const TRANSCRIPT_SCROLL_THRESHOLD = 48;

export function isTranscriptNearBottom(element: Pick<HTMLDivElement, 'scrollHeight' | 'clientHeight' | 'scrollTop'> | null) {
  if (!element) {
    return true;
  }
  return element.scrollHeight - element.clientHeight - element.scrollTop <= TRANSCRIPT_SCROLL_THRESHOLD;
}

function buildCommandCenterContext(baseContext?: AssistantContext | null): AssistantContext {
  if (baseContext?.route && baseContext.route !== '/command-center') {
    return {
      route: baseContext.route,
      entity_type: baseContext.entity_type ?? null,
      entity_id: baseContext.entity_id ?? null,
      page_context: baseContext.page_context ?? null,
    };
  }

  return captureAssistantContext({
    route: '/command-center',
    entity_type: baseContext?.entity_type ?? null,
    entity_id: baseContext?.entity_id ?? null,
    page_context: baseContext?.page_context ?? null,
  });
}

export function useCommandCenter() {
  const [session, setSession] = useState<AssistantSession | null>(null);
  const [sessions, setSessions] = useState<AssistantSessionSummary[]>([]);
  const [messages, setMessages] = useState<AssistantTranscriptMessage[]>([]);
  const [providerStatus, setProviderStatus] = useState<AssistantProviderStatus | null>(null);
  const [preferences, setPreferences] = useState<AssistantPreferencePayload | null>(null);
  const [composerValue, setComposerValue] = useState('');
  const [attachments, setAttachments] = useState<DraftAttachment[]>([]);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [streamingMessageId, setStreamingMessageId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [leadMemory, setLeadMemory] = useState<LeadDetail | null>(null);
  const [proactiveRecommendations, setProactiveRecommendations] = useState<Recommendation[]>([]);
  const [proactiveRecommendationsError, setProactiveRecommendationsError] = useState<string | null>(null);
  const messagesRef = useRef<HTMLDivElement | null>(null);
  const sendInFlightRef = useRef(false);
  const activeStreamAbortRef = useRef<AbortController | null>(null);
  const userStoppedRef = useRef(false);
  const syncSourceRef = useRef(`command-center-${Math.random().toString(36).slice(2)}`);
  const shouldStickTranscriptToBottomRef = useRef(true);
  const transcriptSettledRef = useRef(false);

  function resetTranscriptScrollTracking() {
    shouldStickTranscriptToBottomRef.current = true;
    transcriptSettledRef.current = false;
  }

  function scrollTranscriptToLatest(force = false) {
    if (!messagesRef.current) {
      return;
    }
    if (!force && !shouldStickTranscriptToBottomRef.current) {
      return;
    }
    messagesRef.current.scrollTop = messagesRef.current.scrollHeight;
    shouldStickTranscriptToBottomRef.current = true;
    transcriptSettledRef.current = true;
  }
  const promptTemplates = useMemo(() => [
    {
      id: 'transaction-review',
      label: 'Transaction Review',
      prompt: 'Review this transaction document, extract key dates, identify obligations, and create the next action checklist.',
    },
    {
      id: 'listing-packet',
      label: 'Listing Packet Review',
      prompt: 'Summarize this listing packet, call out the most important marketing details, and flag anything missing or risky.',
    },
    {
      id: 'buyer-follow-up',
      label: 'Buyer Follow-Up',
      prompt: 'Draft a buyer follow-up based on the latest showing context, recommend next steps, and prepare any tasks I should create.',
    },
  ], []);

  function createTranscriptArtifact(role: 'assistant' | 'system', content: string): AssistantTranscriptMessage {
    const createdAt = new Date().toISOString();
    return {
      id: `${role}-artifact-${Date.now()}`,
      role,
      content,
      suggested_prompts: [],
      actions: [],
      attachments: [],
      created_at: createdAt,
    };
  }

  function appendFailureArtifact(content: string) {
    pushMessage(createTranscriptArtifact('system', content));
  }

  function markStreamFailure(placeholderId: string, failureMessage: string) {
    setMessages((current) => current.map((message) => {
      if (message.id !== placeholderId) {
        return message;
      }
      const priorContent = message.content.trim();
      const nextContent = priorContent
        ? `${priorContent}\n\n${failureMessage}`
        : failureMessage;
      return {
        ...message,
        content: nextContent,
        status_text: 'failed',
        agent_run: message.agent_run
          ? {
              ...message.agent_run,
              status: 'failed',
              state: {
                ...message.agent_run.state,
                status: 'failed',
                last_error: failureMessage,
              },
            }
          : null,
      };
    }));
  }

  function markStreamStopped(placeholderId: string) {
    setMessages((current) => current.map((message) => {
      if (message.id !== placeholderId) {
        return message;
      }
      const priorContent = message.content.trim();
      const nextContent = priorContent
        ? `${priorContent}\n\nGeneration stopped by user.`
        : 'Generation stopped by user.';
      return {
        ...message,
        content: nextContent,
        status_text: 'stopped',
        agent_run: message.agent_run
          ? {
              ...message.agent_run,
              status: 'stale',
              state: {
                ...message.agent_run.state,
                status: 'stale',
                last_error: 'Generation stopped by user.',
              },
            }
          : null,
      };
    }));
  }

  function isAbortError(error: unknown) {
    return (
      (error instanceof DOMException && error.name === 'AbortError')
      || (error instanceof Error && error.name === 'AbortError')
    );
  }

  async function loadSession(sessionId?: string, options?: { resetScroll?: boolean }) {
    const existingId = sessionId || (typeof window !== 'undefined' ? window.localStorage.getItem(STORAGE_KEY) : null);
    if (!existingId) return null;
    if (options?.resetScroll) {
      resetTranscriptScrollTracking();
    }
    const existing = await fetchJson<AssistantSession>(`/assistant/sessions/${existingId}`);
    setSession(existing);
    setMessages(mergeTranscriptMessages([], existing.messages));
    return existing;
  }

  async function refreshSessionState(sessionId: string, options?: { broadcast?: boolean }) {
    await Promise.all([refreshSessions(), loadSession(sessionId)]);
    if (options?.broadcast) {
      broadcastAssistantSessionSync(sessionId, syncSourceRef.current);
    }
  }

  function clearDraftComposerState() {
    setComposerValue('');
    setAttachments((current) => {
      current.forEach((attachment) => attachment.previewUrl && URL.revokeObjectURL(attachment.previewUrl));
      return [];
    });
  }

  async function createSession(entityContext?: AssistantContext, title?: string) {
    const initialContext = buildCommandCenterContext(entityContext);
    const created = await sendJson<AssistantSession>('/assistant/sessions', {
      title: title || 'New command center conversation',
      route: '/command-center',
      entity_context: initialContext,
    });
    if (typeof window !== 'undefined') {
      window.localStorage.setItem(STORAGE_KEY, created.id);
    }
    resetTranscriptScrollTracking();
    setSession(created);
    setMessages(created.messages);
    return created;
  }

  async function loadBootstrap() {
    try {
      const [status, sessionList] = await Promise.all([
        fetchJson<AssistantProviderStatus>('/assistant/providers/status'),
        fetchJson<AssistantSessionSummary[]>('/assistant/sessions'),
      ]);
      setProviderStatus(normalizeAssistantProviderStatus(status));
      setSessions(sessionList);
      setPreferences(normalizeAssistantPreferences(await fetchJson<AssistantPreferencePayload>('/assistant/preferences')));
      const pending = consumePendingAssistantContext();
      const loaded = pending?.context
        ? await createSession(
          pending.context,
          pending.context.entity_type === 'lead' && pending.context.entity_id
            ? `Lead ${pending.context.entity_id}`
            : pending.context.page_context?.page_title || 'New command center conversation',
        )
        : await loadSession(undefined, { resetScroll: true });
      if (pending?.prompt) {
        setComposerValue(pending.prompt);
      }
      if (pending?.context?.entity_type === 'lead' && pending.context.entity_id) {
        const detail = await fetchJson<LeadDetail>(`/leads/${pending.context.entity_id}`);
        setLeadMemory(detail);
      } else if ((loaded?.entity_context || {}).entity_type === 'lead' && typeof (loaded?.entity_context || {}).entity_id === 'number') {
        const detail = await fetchJson<LeadDetail>(`/leads/${(loaded?.entity_context || {}).entity_id}`);
        setLeadMemory(detail);
      }
      if (!loaded) {
        await createSession();
      }
      await refreshSessions();
      await refreshProactiveRecommendations(
        pending?.context?.entity_type === 'lead'
          ? 'lead'
          : (loaded?.entity_context || {}).entity_type === 'lead'
            ? 'lead'
            : undefined,
        pending?.context?.entity_id ?? ((loaded?.entity_context || {}).entity_id as number | undefined),
      );
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : 'Unable to load command center.');
    }
  }

  useEffect(() => {
    loadBootstrap();
  }, []);

  useEffect(() => {
    scrollTranscriptToLatest(!transcriptSettledRef.current);
  }, [messages]);

  useEffect(() => {
    const transcript = messagesRef.current;
    if (!transcript) {
      return undefined;
    }

    const handleTranscriptScroll = () => {
      shouldStickTranscriptToBottomRef.current = isTranscriptNearBottom(transcript);
    };

    handleTranscriptScroll();
    transcript.addEventListener('scroll', handleTranscriptScroll, { passive: true });
    return () => transcript.removeEventListener('scroll', handleTranscriptScroll);
  }, [session?.id]);

  useEffect(() => {
    function onExternalContext(event: Event) {
      const customEvent = event as CustomEvent<{
        open?: boolean;
        prompt?: string;
        context?: AssistantContext;
      }>;
      if (!customEvent.detail) return;
      persistPendingAssistantContext({
        prompt: customEvent.detail.prompt,
        context: customEvent.detail.context,
      });
    }
    window.addEventListener('assistant:set-context', onExternalContext as EventListener);
    return () => window.removeEventListener('assistant:set-context', onExternalContext as EventListener);
  }, []);

  useEffect(() => {
    function onSessionSync(event: Event) {
      const detail = (event as CustomEvent<{ sessionId?: string; sourceId?: string }>).detail;
      if (detail?.sourceId === syncSourceRef.current) return;
      if (!session?.id || (detail?.sessionId && detail.sessionId !== session.id)) return;
      void loadSession(session.id).catch(() => null);
    }
    window.addEventListener(ASSISTANT_SESSION_SYNC_EVENT, onSessionSync as EventListener);
    return () => window.removeEventListener(ASSISTANT_SESSION_SYNC_EVENT, onSessionSync as EventListener);
  }, [session?.id]);

  useEffect(() => () => {
    attachments.forEach((attachment) => {
      if (attachment.previewUrl) {
        URL.revokeObjectURL(attachment.previewUrl);
      }
    });
  }, [attachments]);

  useEffect(() => () => {
    activeStreamAbortRef.current?.abort();
  }, []);

  async function refreshSessions() {
    const sessionList = await fetchJson<AssistantSessionSummary[]>('/assistant/sessions');
    setSessions(sessionList);
  }

  async function refreshAssistantMeta() {
    const [status, prefs] = await Promise.all([
      fetchJson<AssistantProviderStatus>('/assistant/providers/status'),
      fetchJson<AssistantPreferencePayload>('/assistant/preferences'),
    ]);
    setProviderStatus(normalizeAssistantProviderStatus(status));
    setPreferences(normalizeAssistantPreferences(prefs));
  }

  useEffect(() => {
    function handleWindowFocus() {
      void refreshAssistantMeta().catch(() => null);
    }

    function handleVisibilityChange() {
      if (document.visibilityState === 'visible') {
        void refreshAssistantMeta().catch(() => null);
      }
    }

    window.addEventListener('focus', handleWindowFocus);
    document.addEventListener('visibilitychange', handleVisibilityChange);
    return () => {
      window.removeEventListener('focus', handleWindowFocus);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, []);

  async function refreshProactiveRecommendations(entityType?: string, entityId?: number) {
    const query = new URLSearchParams({ surface: 'command_center', limit: '5' });
    if (entityType) {
      query.set('entity_type', entityType);
    }
    if (typeof entityId === 'number') {
      query.set('entity_id', String(entityId));
    }
    try {
      const items = await fetchJson<Recommendation[]>(`/proactive/recommendations?${query.toString()}`);
      setProactiveRecommendations(items);
      setProactiveRecommendationsError(null);
      return items;
    } catch (recommendationError) {
      const message = recommendationError instanceof Error ? recommendationError.message : 'Unable to load command-center recommendations.';
      setProactiveRecommendations([]);
      setProactiveRecommendationsError(message);
      return [];
    }
  }

  async function startNewChat() {
    setError(null);
    setLeadMemory(null);
    clearDraftComposerState();
    await createSession();
    await refreshSessions();
    await refreshProactiveRecommendations();
  }

  async function openSession(sessionId: string) {
    setError(null);
    clearDraftComposerState();
    const loaded = await loadSession(sessionId, { resetScroll: true });
    if (loaded && typeof window !== 'undefined') {
      window.localStorage.setItem(STORAGE_KEY, loaded.id);
    }
    if ((loaded?.entity_context || {}).entity_type === 'lead' && typeof (loaded?.entity_context || {}).entity_id === 'number') {
      const detail = await fetchJson<LeadDetail>(`/leads/${(loaded?.entity_context || {}).entity_id}`);
      setLeadMemory(detail);
      await refreshProactiveRecommendations('lead', (loaded?.entity_context || {}).entity_id as number);
    } else {
      setLeadMemory(null);
      await refreshProactiveRecommendations();
    }
  }

  async function renameSession(sessionId: string, title: string) {
    const updated = await fetchJson<AssistantSession>(`/assistant/sessions/${sessionId}`, {
      method: 'PUT',
      body: JSON.stringify({ title }),
      headers: { 'Content-Type': 'application/json' },
    });
    if (session?.id === sessionId) {
      setSession(updated);
    }
    await refreshSessions();
  }

  async function removeSession(sessionId: string) {
    setSessions((current) => current.filter((item) => item.id !== sessionId));
    await fetchJson<{ ok: boolean }>(`/assistant/sessions/${sessionId}`, { method: 'DELETE' });
    if (session?.id === sessionId) {
      if (typeof window !== 'undefined') {
        window.localStorage.removeItem(STORAGE_KEY);
      }
      setSession(null);
      setMessages([]);
      await createSession();
    }
    await refreshSessions();
  }

  async function savePreferences(next: AssistantPreferencePayload) {
    await fetchJson<AssistantPreferencePayload>('/assistant/preferences', {
      method: 'PUT',
      body: JSON.stringify(next),
      headers: { 'Content-Type': 'application/json' },
    });
    await refreshAssistantMeta();
  }

  function addDraftAttachments(nextFiles: File[], source: 'upload' | 'camera' = 'upload') {
    setAttachments((current) => [
      ...current,
      ...nextFiles.map((file) => createDraftAttachment(file, source)),
    ]);
  }

  function removeDraftAttachment(id: string) {
    setAttachments((current) => {
      const match = current.find((attachment) => attachment.id === id);
      if (match?.previewUrl) URL.revokeObjectURL(match.previewUrl);
      return current.filter((attachment) => attachment.id !== id);
    });
  }

  async function uploadAttachments(activeSessionId: string) {
    if (!attachments.length) return [];
    setUploading(true);
    const uploaded: AssistantAttachment[] = [];

    for (const attachment of attachments) {
      if (attachment.status === 'uploaded' && attachment.remote) {
        uploaded.push(attachment.remote);
        continue;
      }
      setAttachments((current) => current.map((item) => (item.id === attachment.id ? { ...item, status: 'uploading', error: undefined } : item)));
      const formData = new FormData();
      formData.append('file', attachment.file);
      try {
        const response = await sendFormData<{ attachment: AssistantAttachment }>(
          `/assistant/sessions/${activeSessionId}/attachments?source=${attachment.source}`,
          formData,
        );
        uploaded.push(response.attachment);
        setAttachments((current) => current.map((item) => (item.id === attachment.id ? { ...item, status: 'uploaded', remote: response.attachment } : item)));
      } catch (uploadError) {
        const message = describeCommandCenterUploadError(attachment.file.name, uploadError);
        setAttachments((current) => current.map((item) => (item.id === attachment.id ? { ...item, status: 'error', error: message } : item)));
        throw new Error(message);
      }
    }

    setUploading(false);
    return uploaded;
  }

  async function sendMessage(override?: string) {
    if (sendInFlightRef.current) return;
    const trimmed = (override ?? composerValue).trim();
    console.log('Composer: sendMessage triggered', { trimmed, attachments: attachments.length });
    if (!trimmed && !attachments.length) return;
    sendInFlightRef.current = true;
    setLoading(true);
    setError(null);
    let placeholderId: string | null = null;

    try {
      const activeSession = session ?? await createSession();
      const uploaded = await uploadAttachments(activeSession.id);
      const attachmentIds = uploaded.map((item) => item.id);
      const createdAt = new Date().toISOString();
      const hasDocumentAttachment = uploaded.some((item) => item.kind === 'pdf');
      const defaultAttachmentPrompt = hasDocumentAttachment
        ? 'Review the uploaded document, identify the document type, summarize the important points, and flag key dates or follow-up tasks.'
        : 'Review the uploaded attachments and tell me what stands out.';

      const optimisticMessages: AssistantTranscriptMessage[] = [];
      if (uploaded.length) {
        optimisticMessages.push({
          id: `system-${Date.now()}`,
          role: 'system',
          content: hasDocumentAttachment
            ? `${uploaded.length} attachment${uploaded.length === 1 ? '' : 's'} uploaded. This thread can now use them for summary, extraction, and follow-up work.`
            : `${uploaded.length} attachment${uploaded.length === 1 ? '' : 's'} uploaded and ready for review in this thread.`,
          suggested_prompts: [],
          actions: [],
          attachments: uploaded,
          created_at: createdAt,
        });
      }

      if (trimmed) {
        optimisticMessages.push({
          id: `user-${Date.now()}`,
          role: 'user',
          content: trimmed,
          suggested_prompts: [],
          actions: [],
          attachments: uploaded,
          created_at: createdAt,
        });
      }

      placeholderId = `assistant-${Date.now()}`;
      optimisticMessages.push({
        id: placeholderId,
        role: 'assistant',
        content: '',
        suggested_prompts: [],
        actions: [],
        attachments: [],
        agent_run: null,
        created_at: createdAt,
      });

      setMessages((current) => mergeTranscriptMessages(current, optimisticMessages));
      setComposerValue('');
      setAttachments((current) => {
        current.forEach((attachment) => attachment.previewUrl && URL.revokeObjectURL(attachment.previewUrl));
        return [];
      });
      setStreamingMessageId(placeholderId);

      console.log('Composer: Starting streamJsonEvents', { 
        url: `/assistant/sessions/${activeSession.id}/messages/stream`,
        payload: {
          content: trimmed || defaultAttachmentPrompt,
          context: buildCommandCenterContext((activeSession.entity_context || {}) as AssistantContext),
          attachment_ids: attachmentIds,
        }
      });

      const messageContext = buildCommandCenterContext((activeSession.entity_context || {}) as AssistantContext);
      const streamAbortController = new AbortController();
      activeStreamAbortRef.current = streamAbortController;
      userStoppedRef.current = false;
      await streamJsonEvents(`/assistant/sessions/${activeSession.id}/messages/stream`, {
        content: trimmed || defaultAttachmentPrompt,
        context: messageContext,
        attachment_ids: attachmentIds,
        selected_provider: preferences?.preferred_provider ?? providerStatus?.selected_provider ?? undefined,
        selected_model: preferences?.preferred_model ?? providerStatus?.selected_model ?? undefined,
      }, {
        onStatus: (payload) => {
          console.log('Composer: Received status event', payload);
          if (payload.text) {
            setMessages((current) => current.map((msg) => (
              msg.id === placeholderId ? { ...msg, status_text: payload.text } : msg
            )));
          }
        },
        onDelta: (payload) => {
          console.log('Composer: Received delta event', payload);
          setMessages((current) => current.map((message) => (
            message.id === placeholderId ? { ...message, content: `${message.content}${payload.content || ''}` } : message
          )));
        },
        onRunUpdate: (payload) => {
          const run = payload as AgentRun;
          setMessages((current) => updateRunOnTranscriptMessage(current, placeholderId!, run));
        },
        onComplete: (payload) => {
          console.log('Composer: Received complete event', payload);
          const finalMessage = payload as AssistantTranscriptMessage;
          setMessages((current) => replaceTranscriptMessage(current, placeholderId!, finalMessage));
        },
      }, { signal: streamAbortController.signal });

      await refreshSessionState(activeSession.id, { broadcast: true });
    } catch (sendError) {
      if (placeholderId && userStoppedRef.current && isAbortError(sendError)) {
        markStreamStopped(placeholderId);
      } else {
        const message = sendError instanceof Error ? sendError.message : 'Unable to send the message.';
        setError(message);
        if (placeholderId) {
          markStreamFailure(placeholderId, `Assistant run failed: ${message}`);
        } else {
          appendFailureArtifact(`Assistant run failed before a response was created: ${message}`);
        }
      }
    } finally {
      activeStreamAbortRef.current = null;
      userStoppedRef.current = false;
      sendInFlightRef.current = false;
      setLoading(false);
      setUploading(false);
      setStreamingMessageId(null);
      await refreshProactiveRecommendations(
        leadMemory ? 'lead' : undefined,
        leadMemory?.id,
      ).catch(() => null);
    }
  }

  async function runAttachmentAction(prompt: string) {
    await sendMessage(prompt);
  }

  async function stopMessage() {
    const activeSessionId = session?.id;
    const placeholderId = streamingMessageId;
    const streamAbortController = activeStreamAbortRef.current;
    if (!activeSessionId || !placeholderId || !streamAbortController) {
      return;
    }

    userStoppedRef.current = true;
    setMessages((current) => current.map((message) => (
      message.id === placeholderId
        ? { ...message, status_text: 'stopping' }
        : message
    )));

    const cancelRequest = sendJson<{ ok: boolean; cancelled: boolean }>(
      `/assistant/sessions/${activeSessionId}/messages/cancel`,
      {},
    ).catch(() => null);
    streamAbortController.abort();

    try {
      await cancelRequest;
    } catch {
      // Abort the local stream even if the backend cancel request races or fails.
    }
  }

  async function confirmAction(action: AssistantActionCard) {
    if (!session) return;
    try {
      const body = { updates: action.result_payload || {} };
      const updated = await sendJson<AssistantActionCard>(`/assistant/sessions/${session.id}/actions/${action.id}/confirm`, {
        method: 'POST',
        body: JSON.stringify(body),
        headers: { 'Content-Type': 'application/json' },
      });
      setMessages((current) =>
        current.map((message) =>
          message.actions.some((item) => item.id === action.id)
            ? { ...message, actions: message.actions.map((item) => (item.id === action.id ? updated : item)) }
            : message,
        ),
      );
      await refreshSessionState(session.id, { broadcast: true });
    } catch (confirmError) {
      const message = confirmError instanceof Error ? confirmError.message : 'Unable to confirm this action.';
      setError(message);
      appendFailureArtifact(`Approval confirmation failed for "${action.title}": ${message}`);
      throw confirmError;
    }
  }

  async function updateAction(action: AssistantActionCard, updates: Record<string, unknown>) {
    if (!session) return;
    try {
      const updated = await updateJson<AssistantActionCard>(`/assistant/sessions/${session.id}/actions/${action.id}`, {
        updates,
      });
      setMessages((current) =>
        current.map((message) =>
          message.actions.some((item) => item.id === action.id)
            ? { ...message, actions: message.actions.map((item) => (item.id === action.id ? updated : item)) }
            : message,
        ),
      );
      await refreshSessionState(session.id, { broadcast: true });
    } catch (updateError) {
      const message = updateError instanceof Error ? updateError.message : 'Unable to update this action draft.';
      setError(message);
      appendFailureArtifact(`Draft update failed for "${action.title}": ${message}`);
      throw updateError;
    }
  }

  async function cancelAction(action: AssistantActionCard) {
    if (!session) return;
    try {
      await fetchJson<{ ok: boolean }>(`/assistant/sessions/${session.id}/actions/${action.id}`, { method: 'DELETE' });
      setMessages((current) =>
        current.map((message) =>
          message.actions.some((item) => item.id === action.id)
            ? { ...message, actions: message.actions.filter((item) => item.id !== action.id) }
            : message,
        ),
      );
      await refreshSessionState(session.id, { broadcast: true });
    } catch (cancelError) {
      const message = cancelError instanceof Error ? cancelError.message : 'Unable to cancel this action draft.';
      setError(message);
      appendFailureArtifact(`Draft cancellation failed for "${action.title}": ${message}`);
      throw cancelError;
    }
  }

  async function decideAgentRun(runId: string, decision: AgentDecisionType, options?: { targetStepId?: string; updates?: Record<string, unknown> }) {
    if (!session) return;
    try {
      const updated = await sendJson<AgentRun>(`/assistant/sessions/${session.id}/runs/${runId}/decision`, {
        decision,
        target_step_id: options?.targetStepId,
        updates: options?.updates || {},
      });
      setMessages((current) => current.map((message) => (
        message.agent_run?.id === runId ? { ...message, agent_run: updated, status_text: updated.status.replace(/_/g, ' ') } : message
      )));
      await refreshSessionState(session.id, { broadcast: true });
    } catch (decisionError) {
      const message = decisionError instanceof Error ? decisionError.message : 'Unable to apply this run decision.';
      setError(message);
      appendFailureArtifact(`Run decision "${decision}" failed: ${message}`);
      throw decisionError;
    }
  }

  const suggestedPrompts = useMemo(() => {
    const latestAssistant = [...messages].reverse().find((message) => message.role === 'assistant' && message.suggested_prompts.length);
    return latestAssistant?.suggested_prompts ?? [
      'Draft a follow-up email to this lead',
      'Summarize this listing packet',
      'Create tasks from this transaction document',
      'Review this property photo and suggest marketing copy',
    ];
  }, [messages]);

  function pushMessage(message: AssistantTranscriptMessage) {
    setMessages((prev) => mergeTranscriptMessages(prev, [message]));
    requestAnimationFrame(() => scrollTranscriptToLatest());
  }

  function pushMessages(newMessages: AssistantTranscriptMessage[]) {
    setMessages((prev) => mergeTranscriptMessages(prev, newMessages));
    requestAnimationFrame(() => scrollTranscriptToLatest());
  }

  return {
    session,
    sessions,
    messages,
    providerStatus,
    preferences,
    composerValue,
    setComposerValue,
    attachments,
    addDraftAttachments,
    removeDraftAttachment,
    loading,
    uploading,
    streamingMessageId,
    error,
    messagesRef,
    suggestedPrompts,
    startNewChat,
    openSession,
    renameSession,
    removeSession,
    savePreferences,
    confirmAction,
    updateAction,
    cancelAction,
    decideAgentRun,
    sendMessage,
    stopMessage,
    runAttachmentAction,
    promptTemplates,
    leadMemory,
    proactiveRecommendations,
    proactiveRecommendationsError,
    refreshProactiveRecommendations,
    pushMessage,
    pushMessages,
  };
}
