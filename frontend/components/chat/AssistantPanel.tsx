'use client';

import { useEffect, useMemo, useState } from 'react';

import { sendJson } from '@/lib/api';
import type { AssistantChatResponse, AssistantMessage, ListingCard } from '@/types/dashboard';

import styles from './AssistantPanel.module.css';

type AssistantPanelProps = {
  listings: ListingCard[];
  selectedListingId: number | null;
  onSelectedListingIdChange: (listingId: number) => void;
};

const QUICK_PROMPTS = [
  'Write MLS-ready listing copy for this property.',
  'Rewrite this for Zillow with a warmer buyer-facing tone.',
  'Draft a follow-up message for a buyer interested in this home.',
];

export default function AssistantPanel({
  listings,
  selectedListingId,
  onSelectedListingIdChange,
}: AssistantPanelProps) {
  const [messages, setMessages] = useState<AssistantMessage[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [sessionId, setSessionId] = useState<string | null>(null);

  const selectedListing = useMemo(
    () => listings.find((listing) => listing.id === selectedListingId) ?? listings[0] ?? null,
    [listings, selectedListingId]
  );

  useEffect(() => {
    if (!selectedListingId && listings[0]) {
      onSelectedListingIdChange(listings[0].id);
    }
  }, [listings, onSelectedListingIdChange, selectedListingId]);

  async function submitMessage(message: string) {
    const trimmed = message.trim();
    if (!trimmed || !selectedListing) {
      return;
    }

    const nextMessages: AssistantMessage[] = [...messages, { role: 'user', content: trimmed }];
    setMessages(nextMessages);
    setInput('');
    setLoading(true);

    try {
      const response = await sendJson<AssistantChatResponse>('/assistant/chat', {
        message: trimmed,
        session_id: sessionId,
        history: nextMessages.slice(-8).map((item) => ({ role: item.role, content: item.content })),
        context: {
          listing_id: selectedListing.id,
          route: 'workspace',
        },
      });

      setSessionId(response.session_id);
      setMessages([...nextMessages, { role: 'assistant', content: response.reply }]);
    } catch (error) {
      const fallback = error instanceof Error ? error.message : 'Assistant request failed.';
      setMessages([...nextMessages, { role: 'assistant', content: fallback }]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className={styles.panel}>
      <div className={styles.header}>
        <div>
          <h2 className={styles.title}>AI Assistant</h2>
          <p className={styles.subtitle}>Generate listing copy, follow-up drafts, and workflow-ready content from live listing context.</p>
        </div>
        <span className={styles.badge}>Workspace</span>
      </div>

      <select
        className={styles.select}
        value={selectedListing?.id ?? ''}
        onChange={(event) => onSelectedListingIdChange(Number(event.target.value))}
      >
        {listings.map((listing) => (
          <option key={listing.id} value={listing.id}>
            {listing.address}
          </option>
        ))}
      </select>

      <div className={styles.quickPrompts}>
        {QUICK_PROMPTS.map((prompt) => (
          <button key={prompt} type="button" className={styles.promptButton} onClick={() => setInput(prompt)}>
            {prompt}
          </button>
        ))}
      </div>

      <div className={styles.messages}>
        {messages.length === 0 ? (
          <div className={styles.empty}>
            Ask for MLS copy, a Zillow rewrite, a lead follow-up, or a short property summary. The assistant will use the selected listing as context.
          </div>
        ) : (
          messages.map((message, index) => (
            <div key={`${message.role}-${index}`} className={message.role === 'user' ? styles.messageUser : styles.message}>
              <span className={styles.messageRole}>{message.role}</span>
              {message.content}
            </div>
          ))
        )}
      </div>

      <div className={styles.composer}>
        <textarea
          className={styles.textarea}
          value={input}
          onChange={(event) => setInput(event.target.value)}
          placeholder="Ask the assistant to write listing copy, follow-up messages, or a property summary."
        />
        <div className={styles.actions}>
          <div className={styles.context}>
            {selectedListing ? `Using listing: ${selectedListing.address}` : 'No listing selected'}
          </div>
          <button type="button" className={styles.send} onClick={() => submitMessage(input)} disabled={loading || !selectedListing || !input.trim()}>
            {loading ? 'Generating...' : 'Send to Assistant'}
          </button>
        </div>
      </div>
    </section>
  );
}
