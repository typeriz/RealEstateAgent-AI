import type { RefObject } from 'react';
import type { AgentDecisionType, AssistantActionCard, AssistantTranscriptMessage } from '@/types/dashboard';

import ChatMessage from './ChatMessage';
import EmptyStatePrompts from './EmptyStatePrompts';
import styles from './CommandCenter.module.css';

type Props = {
  messages: AssistantTranscriptMessage[];
  messagesRef: RefObject<HTMLDivElement | null>;
  onPromptSelect: (prompt: string) => void;
  onConfirmAction?: (action: AssistantActionCard) => Promise<void> | void;
  onUpdateAction?: (action: AssistantActionCard, updates: Record<string, unknown>) => Promise<void> | void;
  onCancelAction?: (action: AssistantActionCard) => Promise<void> | void;
  onRunDecision?: (runId: string, decision: AgentDecisionType, options?: { targetStepId?: string; updates?: Record<string, unknown> }) => void;
  onAttachmentPrompt?: (prompt: string) => void;
};

export default function ChatMessageList({ messages, messagesRef, onPromptSelect, onConfirmAction, onUpdateAction, onCancelAction, onRunDecision, onAttachmentPrompt }: Props) {
  const orderedMessages = messages.length ? [...messages].reverse() : messages;

  return (
    <div className={styles.messageScroller} ref={messagesRef}>
      {orderedMessages.length ? orderedMessages.map((message) => (
        <ChatMessage key={message.id} message={message} onConfirmAction={onConfirmAction} onUpdateAction={onUpdateAction} onCancelAction={onCancelAction} onRunDecision={onRunDecision} onAttachmentPrompt={onAttachmentPrompt} />
      )) : (
        <div className={styles.emptyState}>
          <EmptyStatePrompts onSelect={onPromptSelect} />
        </div>
      )}
    </div>
  );
}
