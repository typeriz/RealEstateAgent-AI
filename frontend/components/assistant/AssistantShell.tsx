'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { usePathname, useRouter } from 'next/navigation';

import AgentRunCard from '@/components/assistant-runtime/AgentRunCard';
import LearningInsightsPanel from '@/components/assistant/LearningInsightsPanel';
import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { fetchJson, resolveApiUrl, sendJson, streamJsonEvents, updateJson } from '@/lib/api';
import { captureAssistantContext } from '@/lib/assistantPageContext';
import {
  ASSISTANT_SESSION_SYNC_EVENT,
  broadcastAssistantSessionSync,
  mergeTranscriptMessages,
  replaceTranscriptMessage,
  updateRunOnTranscriptMessage,
} from '@/lib/assistantRuntimeState';
import {
  ASSISTANT_DEFAULT_PROVIDER,
  ASSISTANT_DEFAULT_MODEL,
  ASSISTANT_DISPLAY_NAME,
  ASSISTANT_OPENAI_COMPATIBLE_MODEL,
  ASSISTANT_ANTHROPIC_MODEL,
  ASSISTANT_NVIDIA_MODEL,
  SUPPORTED_ASSISTANT_PROVIDER_IDS,
  normalizeAssistantPreferences,
  normalizeAssistantProviderStatus,
} from '@/lib/assistantProvider';
import { dispatchAssistantWorkflow, persistAssistantWorkflow, type AssistantWorkflow } from '@/lib/assistantWorkflow';
import { recordRecentAction } from '@/components/system/systemMemory';
import { formatCurrencyValue, formatTimeValue, getClientLocale } from '@/lib/locale';
import type {
  AgentDecisionType,
  AgentRun,
  AssistantActionCard,
  AssistantContext,
  AssistantLearningInsights,
  AssistantPreferencePayload,
  AssistantProviderStatus,
  AssistantSession,
  AssistantTranscriptMessage,
} from '@/types/dashboard';
import { DownloadMatchChooserCard, DownloadReviewCard, PageReviewCard } from '@/components/command-center/ResultCards';

import { AppointmentCard } from './AppointmentCard';
import { LeadRecallResultCard } from './LeadRecallResultCard';
import { DailyIntelligencePanel } from './DailyIntelligencePanel';
import styles from './AssistantShell.module.css';

const STORAGE_KEY = 'assistant-session-id';
const OLLAMA_DEFAULT_MODEL = ASSISTANT_DEFAULT_MODEL;
type PopupTab = 'chat' | 'intelligence' | 'settings';

function buildVisibleProviders(providerStatus: AssistantProviderStatus | null, preferredProvider?: string | null) {
  if (!providerStatus) return [];
  const visible = providerStatus.providers.filter((provider) => SUPPORTED_ASSISTANT_PROVIDER_IDS.has(provider.id));
  if (preferredProvider && !visible.some((provider) => provider.id === preferredProvider)) {
    const preferred = providerStatus.providers.find((provider) => provider.id === preferredProvider);
    if (preferred) visible.push(preferred);
  }
  return visible;
}

function defaultModelForProvider(provider?: string | null) {
  if (provider === 'openai_compatible') return ASSISTANT_OPENAI_COMPATIBLE_MODEL;
  if (provider === 'anthropic') return ASSISTANT_ANTHROPIC_MODEL;
  if (provider === 'nvidia') return ASSISTANT_NVIDIA_MODEL;
  if (provider === 'fallback') return 'deterministic-fallback';
  return OLLAMA_DEFAULT_MODEL;
}

function modelForVisibleProvider(providerStatus: AssistantProviderStatus | null, provider: string) {
  return providerStatus?.providers.find((candidate) => candidate.id === provider)?.model || defaultModelForProvider(provider);
}

function providerDisplayLabel(providerStatus: AssistantProviderStatus | null) {
  if (!providerStatus) return ASSISTANT_DISPLAY_NAME;
  const active = providerStatus.providers.find((provider) => provider.selected);
  if (active?.label) return active.label;
  return providerStatus.selected_provider === 'ollama' ? ASSISTANT_DISPLAY_NAME : 'Assistant';
}

function formatCurrency(value: unknown) {
  const amount = typeof value === 'number' ? value : Number(value);
  return formatCurrencyValue(Number.isFinite(amount) ? amount : 0, getClientLocale());
}

function formatPercent(value: unknown, digits = 1) {
  const amount = typeof value === 'number' ? value : Number(value);
  return `${(Number.isFinite(amount) ? amount : 0).toFixed(digits)}%`;
}

function formatMessageTime(value?: string | null) {
  if (!value) return null;
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return null;
  return formatTimeValue(parsed, getClientLocale(), { hour: 'numeric', minute: '2-digit' });
}

function isFinanceAction(action: AssistantActionCard) {
  return [
    'calculateMortgageScenario',
    'calculateAffordability',
    'calculateLtv',
    'estimateClosingCosts',
    'createProposalSpreadsheet',
    'sendProposalEmail',
  ].includes(action.tool_name);
}

function financeMetrics(action: AssistantActionCard) {
  const payload = action.result_payload || {};
  if (action.tool_name === 'calculateMortgageScenario') {
    return [
      { label: 'Total Payment', value: formatCurrency(payload.total_monthly_payment) },
      { label: 'Loan Amount', value: formatCurrency(payload.loan_amount) },
      { label: 'Down %', value: formatPercent(payload.down_payment_percent) },
    ];
  }
  if (action.tool_name === 'calculateAffordability') {
    return [
      { label: 'Front-End', value: formatPercent(payload.front_end_ratio) },
      { label: 'Back-End', value: formatPercent(payload.back_end_ratio) },
    ];
  }
  if (action.tool_name === 'calculateLtv') {
    return [
      { label: 'LTV', value: formatPercent(payload.ltv) },
    ];
  }
  if (action.tool_name === 'estimateClosingCosts') {
    return [
      { label: 'Low', value: formatCurrency(payload.low) },
      { label: 'Mid', value: formatCurrency(payload.mid) },
      { label: 'High', value: formatCurrency(payload.high) },
    ];
  }
  if (action.tool_name === 'createProposalSpreadsheet' || action.tool_name === 'sendProposalEmail') {
    return [
      { label: 'Proposal', value: String(payload.variant || 'buyer') },
      { label: 'Attachment', value: String(payload.file_name || 'proposal sheet') },
    ];
  }
  return [];
}

function actionOpenLabel(action: AssistantActionCard) {
  const workflow = action.result_payload?.workflow as AssistantWorkflow | undefined;
  if (workflow?.type === 'workspace.studio') {
    return workflow.draft ? 'Send to Listing Draft' : 'Open in Workspace';
  }
  if (workflow?.type === 'lead.note') {
    return 'Open Note Flow';
  }
  if (workflow?.type === 'proposal.compose') {
    return 'Open Proposal';
  }
  if (action.route?.startsWith('/finance')) return 'Open Finance';
  if (action.route?.startsWith('/mail')) return 'Open Mail';
  if (action.route?.startsWith('/calendar')) return 'Open Calendar';
  if (action.route?.startsWith('/tasks')) return 'Open Tasks';
  if (action.route?.startsWith('/leads')) return 'Open Lead';
  if (action.route?.startsWith('/workspace')) return 'Open in Workspace';
  return 'Open';
}

function isModalWorkflow(workflow?: AssistantWorkflow) {
  return workflow?.type === 'task.create'
    || workflow?.type === 'mail.compose'
    || workflow?.type === 'calendar.compose'
    || workflow?.type === 'workspace.studio'
    || workflow?.type === 'lead.note'
    || workflow?.type === 'proposal.compose';
}

function deriveEntityContext(pathname: string): AssistantContext {
  const listingMatch = pathname.match(/^\/listings\/(\d+)/);
  if (listingMatch) {
    return { route: pathname, entity_type: 'listing', entity_id: Number(listingMatch[1]) };
  }
  const leadMatch = pathname.match(/^\/leads\/(\d+)/);
  if (leadMatch) {
    return { route: pathname, entity_type: 'lead', entity_id: Number(leadMatch[1]) };
  }
  return { route: pathname };
}

function buildCurrentAssistantContext(pathname: string, context?: AssistantContext | null): AssistantContext {
  return captureAssistantContext(context ?? deriveEntityContext(pathname));
}

export default function AssistantShell() {
  const pathname = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [session, setSession] = useState<AssistantSession | null>(null);
  const [messages, setMessages] = useState<AssistantTranscriptMessage[]>([]);
  const [contextOverride, setContextOverride] = useState<AssistantContext | null>(null);
  const [providerStatus, setProviderStatus] = useState<AssistantProviderStatus | null>(null);
  const [preferences, setPreferences] = useState<AssistantPreferencePayload | null>(null);
  const [learningInsights, setLearningInsights] = useState<AssistantLearningInsights | null>(null);
  const [learningLoading, setLearningLoading] = useState(false);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [streamingMessageId, setStreamingMessageId] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<PopupTab>('chat');
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();
  const messagesRef = useRef<HTMLDivElement | null>(null);
  const syncSourceRef = useRef(`assistant-shell-${Math.random().toString(36).slice(2)}`);
  const visibleProviders = buildVisibleProviders(providerStatus, preferences?.preferred_provider);
  const orderedMessages = useMemo(() => messages, [messages]);

  function appendFailureArtifact(content: string) {
    setMessages((current) => mergeTranscriptMessages(current, [{
      id: `system-failure-${Date.now()}`,
      role: 'system',
      content,
      suggested_prompts: [],
      actions: [],
      attachments: [],
      created_at: new Date().toISOString(),
    }]));
  }

  async function createFreshSession() {
    const initialContext = buildCurrentAssistantContext(pathname, contextOverride ?? deriveEntityContext(pathname));
    const created = await sendJson<AssistantSession>('/assistant/sessions', {
      route: pathname,
      entity_context: initialContext,
    });
    if (typeof window !== 'undefined') {
      window.localStorage.setItem(STORAGE_KEY, created.id);
    }
    setSession(created);
    setMessages(created.messages);
    setInput('');
    setStreamingMessageId(null);
    setLoading(false);
    setActiveTab('chat');
    return created;
  }

  async function ensureSession() {
    const existingId = typeof window !== 'undefined' ? window.localStorage.getItem(STORAGE_KEY) : null;
    if (existingId) {
      try {
        const existing = await fetchJson<AssistantSession>(`/assistant/sessions/${existingId}`);
        setSession(existing);
        setMessages(mergeTranscriptMessages([], existing.messages));
        return existing;
      } catch {
        window.localStorage.removeItem(STORAGE_KEY);
      }
    }
    return createFreshSession();
  }

  async function refreshSessionState(sessionId: string, options?: { broadcast?: boolean }) {
    const refreshed = await fetchJson<AssistantSession>(`/assistant/sessions/${sessionId}`);
    setSession(refreshed);
    setMessages(mergeTranscriptMessages([], refreshed.messages));
    if (options?.broadcast) {
      broadcastAssistantSessionSync(sessionId, syncSourceRef.current);
    }
  }

  async function refreshAssistantMeta() {
    const [status, prefs] = await Promise.all([
      fetchJson<AssistantProviderStatus>('/assistant/providers/status'),
      fetchJson<AssistantPreferencePayload>('/assistant/preferences'),
    ]);
    setProviderStatus(normalizeAssistantProviderStatus(status));
    setPreferences(normalizeAssistantPreferences(prefs));
  }

  async function refreshLearningInsights() {
    try {
      setLearningLoading(true);
      const insights = await fetchJson<AssistantLearningInsights>('/assistant/learning/insights');
      setLearningInsights(insights);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to load learning insights.');
    } finally {
      setLearningLoading(false);
    }
  }

  async function startNewChat() {
    try {
      await createFreshSession();
      notifySuccess('Started a fresh popup chat.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to start a fresh popup chat.');
    }
  }

  useEffect(() => {
    ensureSession().catch((error: Error) => notifyError(error.message));
    refreshAssistantMeta().catch((error: Error) => notifyError(error.message));
    refreshLearningInsights().catch((error: Error) => notifyError(error.message));
  }, []);

  useEffect(() => {
    setContextOverride(null);
  }, [pathname]);

  useEffect(() => {
    if (messagesRef.current && open && activeTab === 'chat') {
      messagesRef.current.scrollTop = messagesRef.current.scrollHeight;
    }
  }, [messages, open, activeTab]);

  useEffect(() => {
    window.dispatchEvent(new CustomEvent('assistant:open-state', { detail: { open } }));
  }, [open]);

  useEffect(() => {
    function applyShellState(detail?: {
      open?: boolean;
      toggle?: boolean;
      prompt?: string;
      context?: AssistantContext;
    }) {
      if (detail?.toggle) {
        setOpen((current) => {
          const next = !current;
          if (next) {
            setActiveTab('chat');
            if (detail.prompt) {
              setInput(detail.prompt);
            }
            if (detail.context) {
              setContextOverride(detail.context);
            }
          }
          return next;
        });
        return;
      }

      if (typeof detail?.open === 'boolean') {
        setOpen(detail.open);
        if (detail.open) {
          setActiveTab('chat');
          if (detail.prompt) {
            setInput(detail.prompt);
          }
          if (detail.context) {
            setContextOverride(detail.context);
          }
        }
        return;
      }

      if (detail?.prompt) {
        setInput(detail.prompt);
      }
      if (detail?.context) {
        setContextOverride(detail.context);
      }
    }

    function onContextEvent(event: Event) {
      const detail = (event as CustomEvent<{
        open?: boolean;
        toggle?: boolean;
        prompt?: string;
        context?: AssistantContext;
      }>).detail;
      applyShellState(detail);
    }

    function onOpenStateEvent(event: Event) {
      const detail = (event as CustomEvent<{
        open?: boolean;
        toggle?: boolean;
        prompt?: string;
        context?: AssistantContext;
      }>).detail;
      applyShellState(detail);
    }

    window.addEventListener('assistant:set-context', onContextEvent as EventListener);
    window.addEventListener('assistant:set-open', onOpenStateEvent as EventListener);
    return () => {
      window.removeEventListener('assistant:set-context', onContextEvent as EventListener);
      window.removeEventListener('assistant:set-open', onOpenStateEvent as EventListener);
    };
  }, []);

  useEffect(() => {
    function onSessionSync(event: Event) {
      const detail = (event as CustomEvent<{ sessionId?: string; sourceId?: string }>).detail;
      if (detail?.sourceId === syncSourceRef.current) return;
      if (!session?.id || (detail?.sessionId && detail.sessionId !== session.id)) return;
      void ensureSession().catch(() => null);
    }
    window.addEventListener(ASSISTANT_SESSION_SYNC_EVENT, onSessionSync as EventListener);
    return () => window.removeEventListener(ASSISTANT_SESSION_SYNC_EVENT, onSessionSync as EventListener);
  }, [session?.id]);

  async function sendMessage(content: string) {
    const trimmed = content.trim();
    if (!trimmed) return;
    setLoading(true);
    setActiveTab('chat');
    let placeholderId: string | null = null;
    try {
      const activeSession = session ?? await ensureSession();
      const messageContext = buildCurrentAssistantContext(pathname, contextOverride ?? deriveEntityContext(pathname));
      const userMessage: AssistantTranscriptMessage = {
        id: `optimistic-user-${Date.now()}`,
        role: 'user',
        content: trimmed,
        suggested_prompts: [],
        actions: [],
        attachments: [],
        created_at: new Date().toISOString(),
      };
      const streamId = `streaming-${Date.now()}`;
      placeholderId = streamId;
      setStreamingMessageId(streamId);
      setMessages((current) => mergeTranscriptMessages(current, [
        userMessage,
        {
          id: streamId,
          role: 'assistant',
          content: '',
          suggested_prompts: [],
          actions: [],
          attachments: [],
          agent_run: null,
          created_at: new Date().toISOString(),
        },
      ]));
      await streamJsonEvents(`/assistant/sessions/${activeSession.id}/messages/stream`, {
        content: trimmed,
        context: messageContext,
        selected_provider: 'ollama',
        selected_model: preferences?.preferred_model ?? providerStatus?.selected_model ?? OLLAMA_DEFAULT_MODEL,
      }, {
        onStatus: (payload) => {
          setMessages((current) =>
            current.map((message) =>
              message.id === placeholderId
                ? { ...message, status_text: payload.text || null }
                : message,
            ),
          );
        },
        onDelta: (payload) => {
          setMessages((current) =>
            current.map((message) =>
              message.id === placeholderId
                ? { ...message, content: `${message.content}${payload.content || ''}` }
                : message,
            ),
          );
        },
        onRunUpdate: (payload) => {
          const run = payload as AgentRun;
          setMessages((current) => updateRunOnTranscriptMessage(current, placeholderId!, run));
        },
        onComplete: (payload) => {
          const finalMessage = payload as AssistantTranscriptMessage;
          setMessages((current) => replaceTranscriptMessage(current, placeholderId!, finalMessage));
          handleAutoNavigation(finalMessage.actions);
          setStreamingMessageId(null);
        },
      });
      await refreshSessionState(activeSession.id, { broadcast: true });
      setInput('');
    } catch (error) {
      if (placeholderId) {
        setMessages((current) =>
          current.map((message) => (
            message.id === placeholderId
              ? { ...message, content: error instanceof Error ? error.message : 'Assistant request failed.', status_text: 'failed' }
              : message
          )),
        );
      } else {
        appendFailureArtifact(error instanceof Error ? error.message : 'Assistant request failed.');
      }
      setStreamingMessageId(null);
      notifyError(error instanceof Error ? error.message : 'Assistant request failed.');
    } finally {
      setLoading(false);
    }
  }

  function handleAutoNavigation(actions: AssistantActionCard[]) {
    const navigation = actions.find((action) => action.tool_name === 'navigateToRoute' && action.status === 'completed' && action.route);
    const workflow = actions.find((action) => action.result_payload?.workflow)?.result_payload?.workflow as AssistantWorkflow | undefined;
    const primaryAction = actions[0];
    if (primaryAction) {
      recordRecentAction(
        {
          label: primaryAction.title,
          description: primaryAction.description,
          route: primaryAction.route || activeContext.route || pathname,
          workflow,
          meta: 'Assistant',
        },
        'action',
      );
    }
    if (workflow) {
      if (isModalWorkflow(workflow)) {
        dispatchAssistantWorkflow(workflow);
      } else {
        persistAssistantWorkflow(workflow);
      }
    }
    if (navigation?.route) {
      if (workflow && isModalWorkflow(workflow) && navigation.route === '/workspace') {
        return;
      }
      window.dispatchEvent(new CustomEvent('assistant:navigate', { detail: { route: navigation.route } }));
      router.push(navigation.route);
    }
  }

  async function confirmAppointmentSlot(action: AssistantActionCard, slotIndex: number) {
    if (!session) return;
    try {
      const updated = await sendJson<AssistantActionCard>(`/assistant/sessions/${session.id}/actions/${action.id}/confirm-slot`, {
        slot_index: slotIndex,
      });
      setMessages((current) =>
        current.map((message) =>
          message.actions.some((item) => item.id === action.id)
            ? { ...message, actions: message.actions.map((item) => (item.id === action.id ? updated : item)) }
            : message,
        ),
      );
      broadcastAssistantSessionSync(session.id, syncSourceRef.current);
      recordRecentAction({ label: updated.title, description: updated.description, route: updated.route || activeContext.route || pathname, workflow: updated.result_payload?.workflow as AssistantWorkflow | undefined, meta: 'Assistant' }, 'action');
      notifySuccess(updated.title);
      handleAutoNavigation([updated]);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to confirm appointment slot.');
    }
  }

  async function confirmAction(action: AssistantActionCard) {
    if (!session) return;
    try {
      const updated = await sendJson<AssistantActionCard>(`/assistant/sessions/${session.id}/actions/${action.id}/confirm`, {});
      setMessages((current) =>
        current.map((message) =>
          message.actions.some((item) => item.id === action.id)
            ? { ...message, actions: message.actions.map((item) => (item.id === action.id ? updated : item)) }
            : message,
        ),
      );
      broadcastAssistantSessionSync(session.id, syncSourceRef.current);
      recordRecentAction({ label: updated.title, description: updated.description, route: updated.route || activeContext.route || pathname, workflow: updated.result_payload?.workflow as AssistantWorkflow | undefined, meta: 'Assistant' }, 'action');
      notifySuccess(updated.title);
      handleAutoNavigation([updated]);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to confirm assistant action.');
    }
  }

  async function decideAgentRun(
    runId: string,
    decision: AgentDecisionType,
    options?: { targetStepId?: string; updates?: Record<string, unknown> },
  ) {
    if (!session) return;
    try {
      const updated = await sendJson<AgentRun>(`/assistant/sessions/${session.id}/runs/${runId}/decision`, {
        decision,
        target_step_id: options?.targetStepId,
        updates: options?.updates || {},
      });
      setMessages((current) =>
        current.map((message) =>
          message.agent_run?.id === runId
            ? { ...message, agent_run: updated, status_text: updated.status.replace(/_/g, ' ') }
            : message,
        ),
      );
      broadcastAssistantSessionSync(session.id, syncSourceRef.current);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to update the agent run.');
    }
  }

  async function savePreferences() {
    if (!preferences) return;
    try {
      const updated = await updateJson<AssistantPreferencePayload>('/assistant/preferences', preferences);
      setPreferences(normalizeAssistantPreferences(updated));
      const status = await fetchJson<AssistantProviderStatus>('/assistant/providers/status');
      setProviderStatus(normalizeAssistantProviderStatus(status));
      await refreshLearningInsights();
      notifySuccess('Assistant settings saved.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to save assistant settings.');
    }
  }

  async function resetLearning() {
    try {
      const reset = await sendJson<AssistantLearningInsights>('/assistant/learning/reset', {});
      setLearningInsights(reset);
      notifySuccess('Assistant learning has been reset for your profile.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to reset assistant learning.');
    }
  }

  const activeContext = buildCurrentAssistantContext(pathname, contextOverride ?? deriveEntityContext(pathname));
  const hasMessages = orderedMessages.length > 0;
  const providerSummary = providerStatus
    ? `${providerDisplayLabel(providerStatus)} | ${providerStatus.selected_model}`
    : 'Loading provider status...';

  if (pathname === '/' || pathname?.startsWith('/command-center')) {
    return <ToastStack toasts={toasts} onDismiss={dismissToast} />;
  }

  function renderActionCard(action: AssistantActionCard) {
    const payload = action.result_payload || {};
    if (action.tool_name === 'searchCRMIntelligence') {
      const items = (action.result_payload?.items as any[]) || [];
      return (
        <div key={action.id} className={styles.searchResultGroup}>
          {items.map((item) => (
            <LeadRecallResultCard
              key={item.id}
              lead={item}
              onOpenLead={(id) => {
                router.push(`/leads/${id}`);
                setOpen(false);
              }}
              onAction={(id, type) => {
                const leadName = items.find((candidate) => candidate.id === id)?.name || 'this lead';
                if (type === 'task') {
                  setInput(`Create a task for ${leadName}: `);
                } else if (type === 'sms') {
                  setInput(`Draft an SMS to ${leadName}: `);
                }
                setActiveTab('chat');
              }}
            />
          ))}
          {items.length === 0 && <div className={styles.emptyResults}>No matching leads found.</div>}
        </div>
      );
    }

    if (payload.type === 'download_match_candidates') {
      const candidates = Array.isArray(payload.candidates) ? payload.candidates as Array<Record<string, any>> : [];
      return (
        <div key={action.id} className={styles.searchResultGroup}>
          <DownloadMatchChooserCard
            query={String(payload.reference || payload.query || 'matching downloads')}
            candidates={candidates.map((item) => ({
              id: String(item.id || ''),
              filename: String(item.filename || 'Managed download'),
              category: String(item.category || 'file'),
              source_label: String(item.source_label || 'downloads'),
              created_at: typeof item.created_at === 'string' ? item.created_at : null,
              use_prompt: String(item.use_prompt || `Review managed download ${String(item.id || '')}`),
            }))}
            onChoose={(prompt) => { void sendMessage(prompt); }}
            onOpen={(downloadId) => router.push(`/downloads?download=${downloadId}&preview=1`)}
          />
        </div>
      );
    }

    if (payload.type === 'download_review' || payload.type === 'download_review_unavailable') {
      const download = payload.download && typeof payload.download === 'object' ? payload.download as Record<string, any> : {};
      const suggestedPrompts = Array.isArray(payload.suggested_prompts)
        ? (payload.suggested_prompts as unknown[]).map((item) => ({
            label: String(item).toLowerCase().includes('attach') ? 'Attach to Draft' : String(item).toLowerCase().includes('compare') ? 'Compare to CA' : 'Follow up',
            prompt: String(item),
          }))
        : [];
      const csvPayload = payload.csv_preview && typeof payload.csv_preview === 'object' ? payload.csv_preview as Record<string, unknown> : null;
      const csvPreview = csvPayload
        ? {
            headers: Array.isArray(csvPayload.headers) ? (csvPayload.headers as string[]) : [],
            rows: Array.isArray(csvPayload.rows) ? (csvPayload.rows as string[][]) : [],
          }
        : null;
      return (
        <div key={action.id} className={styles.searchResultGroup}>
          <DownloadReviewCard
            name={String(download.filename || action.title)}
            category={String(download.category || 'file')}
            sourceLabel={typeof download.source_label === 'string' ? download.source_label : undefined}
            summary={String(payload.assistant_answer || payload.summary || action.description)}
            highlights={Array.isArray(payload.highlights) ? (payload.highlights as string[]) : []}
            excerpt={typeof payload.excerpt === 'string' ? payload.excerpt : null}
            csvPreview={csvPreview}
            previewKind={typeof payload.preview_kind === 'string' ? payload.preview_kind : null}
            unavailable={payload.type === 'download_review_unavailable'}
            onOpen={() => {
              if (action.route) {
                router.push(action.route);
              }
            }}
            onAttach={() => { void sendMessage('Attach that to an email draft'); }}
            onPromptSelect={(prompt) => { void sendMessage(prompt); }}
            suggestedPrompts={suggestedPrompts}
          />
        </div>
      );
    }

    if (payload.type === 'page_review') {
      const page = payload.page && typeof payload.page === 'object' ? payload.page as Record<string, any> : {};
      const sections = Array.isArray(payload.key_sections)
        ? (payload.key_sections as Array<Record<string, unknown>>).map((item) => ({
            title: String(item.title || 'Section'),
            summary: String(item.summary || 'Visible on screen.'),
          }))
        : [];
      const suggestedPrompts = Array.isArray(payload.suggested_prompts)
        ? (payload.suggested_prompts as Array<Record<string, unknown>>).map((item) => ({
            label: String(item.label || 'Try this'),
            prompt: String(item.prompt || ''),
          })).filter((item) => item.prompt)
        : [];
      return (
        <div key={action.id} className={styles.searchResultGroup}>
          <PageReviewCard
            pageTitle={String(page.title || action.title)}
            routeLabel={typeof page.route === 'string' ? page.route : undefined}
            focus={typeof page.focus === 'string' ? page.focus : null}
            summary={String(payload.assistant_answer || payload.summary || action.description)}
            sections={sections}
            findings={Array.isArray(payload.findings) ? (payload.findings as string[]) : []}
            nextSteps={Array.isArray(payload.recommended_next_steps) ? (payload.recommended_next_steps as string[]) : []}
            onOpen={() => {
              if (action.route) {
                router.push(action.route);
                setOpen(false);
              }
            }}
            onPromptSelect={(prompt) => { void sendMessage(prompt); }}
            suggestedPrompts={suggestedPrompts}
          />
        </div>
      );
    }

    if (action.tool_name === 'proposeAppointmentSlots' || action.tool_name === 'confirmAppointment') {
      return (
        <AppointmentCard 
          key={action.id} 
          action={action} 
          onConfirmProposal={confirmAppointmentSlot} 
        />
      );
    }

    if (isFinanceAction(action)) {
      const openLabel = actionOpenLabel(action);
      return (
        <div key={action.id} className={`${styles.actionCard} ${styles.financeCard}`}>
          <div className={styles.actionTop}>
            <strong>{action.title}</strong>
            <span className={`${styles.actionStatus} ${action.status === 'completed' ? styles.completed : action.status === 'pending_confirmation' ? styles.pending : styles.failed}`}>
              {action.status.replace('_', ' ')}
            </span>
          </div>
          <div className={styles.financeMetrics}>
            {financeMetrics(action).map((metric) => (
              <div key={metric.label} className={styles.financeMetric}>
                <span>{metric.label}</span>
                <strong>{metric.value}</strong>
              </div>
            ))}
          </div>
          <div className={styles.actionDescription}>{action.description}</div>
          {typeof action.result_payload?.band === 'string' ? <div className={styles.financeNote}>{String(action.result_payload.band)}</div> : null}
          {typeof action.result_payload?.interpretation === 'string' ? <div className={styles.financeNote}>{String(action.result_payload.interpretation)}</div> : null}
          <div className={styles.actionButtons}>
            {action.route ? (
              <button
                type="button"
                className={styles.secondaryButton}
                onClick={() => {
                  if (action.result_payload?.workflow) {
                    const workflow = action.result_payload.workflow as AssistantWorkflow;
                    if (isModalWorkflow(workflow)) {
                      dispatchAssistantWorkflow(workflow);
                    } else {
                      persistAssistantWorkflow(workflow);
                    }
                  }
                  if (action.route && !(action.result_payload?.workflow && isModalWorkflow(action.result_payload.workflow as AssistantWorkflow))) {
                    router.push(action.route);
                  }
                }}
              >
                {openLabel}
              </button>
            ) : null}
            {typeof action.result_payload?.download_url === 'string' ? (
              <a
                className={styles.secondaryButton}
                href={resolveApiUrl(action.result_payload.download_url)}
                target="_blank"
                rel="noreferrer"
              >
                Download Sheet
              </a>
            ) : null}
            {action.requires_confirmation && action.status === 'pending_confirmation' ? (
              <button type="button" className={styles.primaryButton} onClick={() => confirmAction(action)}>Confirm</button>
            ) : null}
          </div>
        </div>
      );
    }

    return (
      <div key={action.id} className={styles.actionCard}>
        <div className={styles.actionTop}>
          <strong>{action.title}</strong>
          <span className={`${styles.actionStatus} ${action.status === 'completed' ? styles.completed : action.status === 'pending_confirmation' ? styles.pending : styles.failed}`}>
            {action.status.replace('_', ' ')}
          </span>
        </div>
        <div className={styles.actionDescription}>{action.description}</div>
        <div className={styles.actionButtons}>
          {action.route ? (
            <button
              type="button"
              className={styles.secondaryButton}
              onClick={() => {
                if (action.result_payload?.workflow) {
                  const workflow = action.result_payload.workflow as AssistantWorkflow;
                  if (isModalWorkflow(workflow)) {
                    dispatchAssistantWorkflow(workflow);
                  } else {
                    persistAssistantWorkflow(workflow);
                  }
                }
                if (action.route && !(action.result_payload?.workflow && isModalWorkflow(action.result_payload.workflow as AssistantWorkflow))) {
                  router.push(action.route);
                }
              }}
            >
              {actionOpenLabel(action)}
            </button>
          ) : null}
          {typeof action.result_payload?.download_url === 'string' ? (
            <a
              className={styles.secondaryButton}
              href={resolveApiUrl(action.result_payload.download_url)}
              target="_blank"
              rel="noreferrer"
            >
              Download
            </a>
          ) : null}
          {action.requires_confirmation && action.status === 'pending_confirmation' ? (
            <button type="button" className={styles.primaryButton} onClick={() => confirmAction(action)}>Confirm</button>
          ) : null}
        </div>
      </div>
    );
  }

  return (
    <>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />

      <button type="button" className={styles.launcher} onClick={() => setOpen((current) => !current)}>
        <span className={styles.launcherLabel}>Assistant</span>
        <span className={styles.launcherMeta}>{providerDisplayLabel(providerStatus)}</span>
      </button>

      <aside className={`${styles.panel} ${open ? styles.panelOpen : ''}`}>
        <div className={styles.header}>
          <div className={styles.headerCopy}>
            <div className={styles.eyebrow}>{preferences?.assistant_name || 'Ziza'}</div>
            <h2 className={styles.title}>Operations Copilot</h2>
            <div className={styles.subtitle}>{providerSummary}</div>
          </div>
          <div className={styles.headerActions}>
            <button type="button" className={styles.iconButton} onClick={startNewChat}>New Chat</button>
            <button type="button" className={styles.iconButton} onClick={() => setOpen(false)}>Close</button>
          </div>
        </div>

        <div className={styles.tabRow} role="tablist" aria-label="Assistant popup sections">
          <button
            id="assistant-tab-chat"
            type="button"
            role="tab"
            aria-selected={activeTab === 'chat'}
            aria-controls="assistant-panel-chat"
            className={`${styles.tabButton} ${activeTab === 'chat' ? styles.tabButtonActive : ''}`}
            onClick={() => setActiveTab('chat')}
          >
            Chat
          </button>
          <button
            id="assistant-tab-intelligence"
            type="button"
            role="tab"
            aria-selected={activeTab === 'intelligence'}
            aria-controls="assistant-panel-intelligence"
            className={`${styles.tabButton} ${activeTab === 'intelligence' ? styles.tabButtonActive : ''}`}
            onClick={() => setActiveTab('intelligence')}
          >
            Intelligence
          </button>
          <button
            id="assistant-tab-settings"
            type="button"
            role="tab"
            aria-selected={activeTab === 'settings'}
            aria-controls="assistant-panel-settings"
            className={`${styles.tabButton} ${activeTab === 'settings' ? styles.tabButtonActive : ''}`}
            onClick={() => setActiveTab('settings')}
          >
            Settings
          </button>
        </div>

        <div className={styles.panelBody}>
          {activeTab === 'chat' ? (
            <section id="assistant-panel-chat" role="tabpanel" aria-labelledby="assistant-tab-chat" className={styles.chatPanel}>
              <div className={styles.composerCard}>
                <textarea
                  className={styles.textarea}
                  value={input}
                  onChange={(event) => setInput(event.target.value)}
                  placeholder="Handle this lead. Review this document. Draft the next email. Tell me what matters on this page."
                />
                <div className={styles.composerActions}>
                  <div className={styles.contextText}>
                    {activeContext.entity_type && activeContext.entity_id ? `${activeContext.route} (${activeContext.entity_type} ${activeContext.entity_id})` : activeContext.route}
                  </div>
                  <button type="button" className={styles.primaryButton} onClick={() => sendMessage(input)} disabled={loading || !input.trim()}>
                    {loading || streamingMessageId ? 'Working...' : 'Send'}
                  </button>
                </div>
              </div>
              <div className={styles.messagesCard}>
                <div className={styles.messagesHeader}>
                  <div className={styles.messagesTitle}>Conversation</div>
                  <div className={styles.messagesMeta}>{streamingMessageId ? 'Streaming reply...' : hasMessages ? `${orderedMessages.length} messages` : 'Waiting for your first command'}</div>
                </div>
                <div className={styles.messages} ref={messagesRef}>
                  {!hasMessages ? (
                    <div className={styles.emptyState}>
                      Give the operator a goal. It will review the current context, take the safe next steps, and stage anything risky for approval.
                    </div>
                  ) : (
                    orderedMessages.map((message) => {
                      const timeLabel = formatMessageTime(message.created_at);
                      return (
                        <article
                          key={message.id}
                          className={`${styles.messageBubble} ${message.role === 'user' ? styles.userBubble : styles.assistantBubble}`}
                        >
                          <div className={styles.messageHeader}>
                            <div className={styles.messageRole}>{message.role === 'user' ? 'You' : preferences?.assistant_name || 'Ziza'}</div>
                            {timeLabel ? <div className={styles.messageTime}>{timeLabel}</div> : null}
                          </div>
                          {message.status_text ? <div className={styles.messageStatus}>{message.status_text}</div> : null}
                          <div className={styles.messageText}>{message.content}</div>
                          {message.agent_run ? (
                            <AgentRunCard
                              run={message.agent_run}
                              onDecision={(decision, options) => decideAgentRun(message.agent_run!.id, decision, options)}
                              onRetry={() => { void sendMessage(message.agent_run!.goal.goal); }}
                            />
                          ) : null}
                          {message.actions.length ? (
                            <div className={styles.actionList}>
                              {message.actions.map((action) => renderActionCard(action))}
                            </div>
                          ) : null}
                        </article>
                      );
                    })
                  )}
                </div>
              </div>
            </section>
          ) : null}

          {activeTab === 'intelligence' ? (
            <section id="assistant-panel-intelligence" role="tabpanel" aria-labelledby="assistant-tab-intelligence" className={styles.utilityPanel}>
              <LearningInsightsPanel insights={learningInsights} loading={learningLoading} onRefresh={() => { void refreshLearningInsights(); }} />
              {session ? (
                <DailyIntelligencePanel
                  sessionId={session.id}
                  onActionComplete={(message: AssistantTranscriptMessage) => {
                    setMessages((current) => mergeTranscriptMessages(current, [message]));
                    setActiveTab('chat');
                  }}
                />
              ) : (
                <div className={styles.emptyState}>Start a chat session to load today&apos;s assistant brief.</div>
              )}
            </section>
          ) : null}

          {activeTab === 'settings' ? (
            <section id="assistant-panel-settings" role="tabpanel" aria-labelledby="assistant-tab-settings" className={styles.utilityPanel}>
              {preferences && providerStatus ? (
                <div className={styles.settingsPanel}>
                  <label className={styles.field}>
                    <span>Name</span>
                    <input value={preferences.assistant_name} onChange={(event) => setPreferences((current) => current ? { ...current, assistant_name: event.target.value } : current)} />
                  </label>
                  <label className={styles.field}>
                    <span>Provider</span>
                    <select
                      value={preferences.preferred_provider || providerStatus.selected_provider || ASSISTANT_DEFAULT_PROVIDER}
                      onChange={(event) =>
                        setPreferences((current) => {
                          if (!current) return current;
                          const provider = event.target.value;
                          return {
                            ...current,
                            preferred_provider: provider,
                            preferred_model: modelForVisibleProvider(providerStatus, provider),
                          };
                        })
                      }
                    >
                      {visibleProviders.map((provider) => (
                        <option key={provider.id} value={provider.id}>
                          {provider.label}{provider.configured ? '' : ' (unconfigured)'}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className={styles.field}>
                    <span>Model</span>
                    <input value={(preferences.preferred_model ?? providerStatus.selected_model) || defaultModelForProvider(preferences.preferred_provider)} onChange={(event) => setPreferences((current) => current ? { ...current, preferred_model: event.target.value } : current)} />
                  </label>
                  <label className={styles.field}>
                    <span>Tone</span>
                    <input value={preferences.tone_style} onChange={(event) => setPreferences((current) => current ? { ...current, tone_style: event.target.value } : current)} />
                  </label>
                  <label className={styles.checkboxRow}>
                    <input type="checkbox" checked={preferences.confirm_high_risk_actions} onChange={(event) => setPreferences((current) => current ? { ...current, confirm_high_risk_actions: event.target.checked } : current)} />
                    <span>Confirm high-risk actions</span>
                  </label>
                  <label className={styles.checkboxRow}>
                    <input type="checkbox" checked={preferences.learning_enabled} onChange={(event) => setPreferences((current) => current ? { ...current, learning_enabled: event.target.checked } : current)} />
                    <span>Learning loop enabled</span>
                  </label>
                  <div className={styles.actionButtons}>
                    <button type="button" className={styles.secondaryButton} onClick={resetLearning}>
                      Reset Learning
                    </button>
                  </div>
                  <button type="button" className={styles.primaryButton} onClick={savePreferences}>Save Settings</button>
                </div>
              ) : (
                <div className={styles.emptyState}>Loading assistant settings...</div>
              )}
            </section>
          ) : null}
        </div>
      </aside>
    </>
  );
}
