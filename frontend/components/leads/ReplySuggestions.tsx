'use client';

import type { ReplySuggestion, ReplySuggestionStrategy, ReplySuggestionTone } from '@/types/dashboard';

import styles from './ReplySuggestions.module.css';

type Props = {
  suggestions: ReplySuggestion[];
  tone: ReplySuggestionTone;
  strategy: ReplySuggestionStrategy;
  loading: boolean;
  hidden: boolean;
  onToneChange: (value: ReplySuggestionTone) => void;
  onStrategyChange: (value: ReplySuggestionStrategy) => void;
  onRegenerate: () => void;
  onDismiss: () => void;
  onShow: () => void;
  onInsert: (text: string, mode: 'replace' | 'append') => void;
  onCopy: (text: string) => void;
};

const strategyLabels: Record<ReplySuggestionStrategy, string> = {
  auto: 'Auto',
  qualify: 'Qualify',
  book_appointment: 'Book',
  finance: 'Finance',
  re_engage: 'Re-engage',
  follow_up: 'Follow-up',
};

export default function ReplySuggestions({
  suggestions,
  tone,
  strategy,
  loading,
  hidden,
  onToneChange,
  onStrategyChange,
  onRegenerate,
  onDismiss,
  onShow,
  onInsert,
  onCopy,
}: Props) {
  if (hidden) {
    return (
      <div className={styles.collapsedBar}>
        <div>
          <span className={styles.eyebrow}>Suggested replies</span>
          <strong>Suggestions hidden for this thread</strong>
        </div>
        <button type="button" className={styles.secondaryButton} onClick={onShow}>
          Show
        </button>
      </div>
    );
  }

  return (
    <section className={styles.card}>
      <div className={styles.header}>
        <div>
          <div className={styles.eyebrow}>Suggested replies</div>
          <h3 className={styles.title}>Reply faster without leaving the thread</h3>
        </div>
        <div className={styles.headerActions}>
          <select className={styles.select} value={tone} onChange={(event) => onToneChange(event.target.value as ReplySuggestionTone)}>
            <option value="friendly">Friendly</option>
            <option value="professional">Professional</option>
            <option value="urgent">Urgent</option>
            <option value="luxury">Luxury</option>
          </select>
          <select className={styles.select} value={strategy} onChange={(event) => onStrategyChange(event.target.value as ReplySuggestionStrategy)}>
            {Object.entries(strategyLabels).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
          <button type="button" className={styles.secondaryButton} onClick={onRegenerate} disabled={loading}>
            {loading ? 'Refreshing...' : 'Regenerate'}
          </button>
          <button type="button" className={styles.ghostButton} onClick={onDismiss}>
            Hide
          </button>
        </div>
      </div>
      <div className={styles.list}>
        {suggestions.map((suggestion) => (
          <article key={suggestion.id} className={styles.suggestion}>
            <div className={styles.topRow}>
              <div className={styles.metaChips}>
                <span className={styles.metaChip}>{strategyLabels[suggestion.strategy]}</span>
                <span className={styles.metaChip}>{suggestion.tone}</span>
                <span className={styles.metaChip}>{Math.round(suggestion.confidence * 100)}% match</span>
              </div>
            </div>
            <p className={styles.text}>{suggestion.text}</p>
            {suggestion.source_context_summary ? <div className={styles.context}>{suggestion.source_context_summary}</div> : null}
            {suggestion.learning_explanation ? <div className={styles.learningNote}>{suggestion.learning_explanation}</div> : null}
            <div className={styles.actions}>
              <button type="button" className={styles.primaryButton} onClick={() => onInsert(suggestion.text, 'replace')}>
                Use reply
              </button>
              <button type="button" className={styles.secondaryButton} onClick={() => onInsert(suggestion.text, 'append')}>
                Append
              </button>
              <button type="button" className={styles.secondaryButton} onClick={() => onCopy(suggestion.text)}>
                Copy
              </button>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}
