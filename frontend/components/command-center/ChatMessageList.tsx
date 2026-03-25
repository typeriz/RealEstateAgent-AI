import type { RefObject } from 'react';
import type { AssistantActionCard, AssistantTranscriptMessage } from '@/types/dashboard';

import ChatMessage from './ChatMessage';
import EmptyStatePrompts from './EmptyStatePrompts';
import styles from './CommandCenter.module.css';

type Props = {
  messages: AssistantTranscriptMessage[];
  messagesRef: RefObject<HTMLDivElement | null>;
  onPromptSelect: (prompt: string) => void;
  onConfirmAction?: (action: AssistantActionCard) => void;
  onAttachmentPrompt?: (prompt: string) => void;
};

export default function ChatMessageList({ messages, messagesRef, onPromptSelect, onConfirmAction, onAttachmentPrompt }: Props) {
  return (
    <div className={styles.messageScroller} ref={messagesRef}>
      {messages.length ? messages.map((message) => (
        <ChatMessage key={message.id} message={message} onConfirmAction={onConfirmAction} onAttachmentPrompt={onAttachmentPrompt} />
      )) : (
        <div className={styles.emptyState}>
          <EmptyStatePrompts onSelect={onPromptSelect} />
        </div>
      )}
    </div>
  );
}
