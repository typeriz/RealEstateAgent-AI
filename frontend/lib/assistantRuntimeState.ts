import type { AgentRun, AssistantTranscriptMessage } from '@/types/dashboard';

export const ASSISTANT_SESSION_SYNC_EVENT = 'assistant:session-sync';

function runIdForMessage(message: AssistantTranscriptMessage): string | null {
  return typeof message.agent_run?.id === 'string' ? message.agent_run.id : null;
}

function isOptimisticId(id: string) {
  return id.startsWith('optimistic-') || id.startsWith('user-') || id.startsWith('assistant-') || id.startsWith('system-') || id.startsWith('streaming-');
}

function messageSignature(message: AssistantTranscriptMessage): string | null {
  const content = message.content.trim();
  if (!content) return null;
  const attachmentIds = Array.isArray(message.attachments)
    ? message.attachments.map((attachment) => attachment.id).join(',')
    : '';
  return `${message.role}:${content}:${attachmentIds}`;
}

function normalizeMessages(messages: AssistantTranscriptMessage[]) {
  const ordered: AssistantTranscriptMessage[] = [];
  const byMessageId = new Map<string, AssistantTranscriptMessage>();
  const messageIdsByRunId = new Map<string, string>();
  const messageIdsBySignature = new Map<string, string>();

  for (const message of messages) {
    const runId = runIdForMessage(message);
    const signature = messageSignature(message);
    const existingById = byMessageId.get(message.id);
    if (existingById) {
      byMessageId.set(message.id, { ...existingById, ...message });
      continue;
    }
    if (runId) {
      const existingMessageId = messageIdsByRunId.get(runId);
      if (existingMessageId && existingMessageId !== message.id) {
        const index = ordered.findIndex((item) => item.id === existingMessageId);
        if (index >= 0) {
          ordered[index] = message;
          byMessageId.delete(existingMessageId);
          byMessageId.set(message.id, message);
          messageIdsByRunId.set(runId, message.id);
          continue;
        }
      }
      messageIdsByRunId.set(runId, message.id);
    }
    if (signature) {
      const existingMessageId = messageIdsBySignature.get(signature);
      if (existingMessageId && existingMessageId !== message.id) {
        const index = ordered.findIndex((item) => item.id === existingMessageId);
        if (index >= 0) {
          const existing = ordered[index];
          const replacement = isOptimisticId(existing.id) && !isOptimisticId(message.id) ? message : existing;
          ordered[index] = replacement;
          byMessageId.delete(existingMessageId);
          byMessageId.set(replacement.id, replacement);
          messageIdsBySignature.set(signature, replacement.id);
          if (runId) {
            messageIdsByRunId.set(runId, replacement.id);
          }
          continue;
        }
      }
      messageIdsBySignature.set(signature, message.id);
    }
    ordered.push(message);
    byMessageId.set(message.id, message);
  }

  return ordered.map((message) => byMessageId.get(message.id) || message);
}

export function mergeTranscriptMessages(
  current: AssistantTranscriptMessage[],
  incoming: AssistantTranscriptMessage[],
): AssistantTranscriptMessage[] {
  return normalizeMessages([...current, ...incoming]);
}

export function replaceTranscriptMessage(
  current: AssistantTranscriptMessage[],
  placeholderId: string,
  next: AssistantTranscriptMessage,
): AssistantTranscriptMessage[] {
  return normalizeMessages(current.map((message) => (message.id === placeholderId ? next : message)));
}

export function updateRunOnTranscriptMessage(
  current: AssistantTranscriptMessage[],
  placeholderId: string,
  run: AgentRun,
): AssistantTranscriptMessage[] {
  return normalizeMessages(
    current.map((message) => (
      message.id === placeholderId
        ? {
            ...message,
            agent_run: run,
            status_text: run.status.replace(/_/g, ' '),
          }
        : message
    )),
  );
}

export function broadcastAssistantSessionSync(sessionId: string, sourceId?: string) {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new CustomEvent(ASSISTANT_SESSION_SYNC_EVENT, { detail: { sessionId, sourceId } }));
}
