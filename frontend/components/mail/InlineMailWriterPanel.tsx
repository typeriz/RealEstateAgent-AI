'use client';

import styles from './InlineMailWriterPanel.module.css';

type MailReplyDraftResponse = {
  subject: string;
  body: string;
  context_scope: string[];
  fallback_used: boolean;
};

type InlineWriterSuggestion = MailReplyDraftResponse & {
  instruction: string;
};

type QuickAction = {
  label: string;
  instruction: string;
};

type Props = {
  busy: boolean;
  error: string | null;
  latestReply: MailReplyDraftResponse | null;
  prompt: string;
  promptDisabled: boolean;
  quickActions: QuickAction[];
  suggestion: InlineWriterSuggestion | null;
  onApplySuggestion: () => void;
  onDismissSuggestion: () => void;
  onPromptChange: (value: string) => void;
  onQuickAction: (instruction: string) => void;
  onSubmitPrompt: () => void;
};

function getContextLabel(scope: string): string | null {
  switch (scope) {
    case 'email_thread':
      return 'Thread context';
    case 'app_context':
      return 'Lead context';
    case 'current_message':
      return 'Message only';
    default:
      return null;
  }
}

function getContextChips(result: MailReplyDraftResponse | null) {
  if (!result) return [];
  const chips = result.context_scope.map(getContextLabel).filter((value): value is string => Boolean(value));
  if (result.fallback_used && !chips.includes('Message only')) {
    chips.push('Message only');
  }
  return [...new Set(chips)];
}

export default function InlineMailWriterPanel({
  busy,
  error,
  latestReply,
  prompt,
  promptDisabled,
  quickActions,
  suggestion,
  onApplySuggestion,
  onDismissSuggestion,
  onPromptChange,
  onQuickAction,
  onSubmitPrompt,
}: Props) {
  const activeResult = suggestion ?? latestReply;
  const contextChips = getContextChips(activeResult);
  const statusLabel = busy ? 'Drafting' : suggestion ? 'Review needed' : latestReply ? 'Ready' : 'Idle';
  const title = busy
    ? latestReply
      ? 'Refreshing your reply'
      : 'Writing a reply from this thread'
    : suggestion
      ? 'Revision ready to review'
      : latestReply
        ? 'Reply draft ready'
        : 'Shape this draft with AI';
  const description = suggestion
    ? 'Your current draft stays in place until you apply this version.'
    : busy
      ? 'Reading the thread and assembling a polished first pass.'
      : latestReply?.fallback_used
        ? 'Generated from this message only'
        : latestReply
          ? 'Built from the available thread and related app context.'
          : 'Use a focused prompt to tighten tone, shorten the draft, or ask for a stronger next step.';

  return (
    <section className={styles.panel} aria-label="AI reply draft">
      <div className={styles.header}>
        <div className={styles.headerCopy}>
          <div className={styles.eyebrow}>AI reply draft</div>
          <h3 className={styles.title}>{title}</h3>
          <p className={styles.description}>{description}</p>
        </div>
        <span className={`${styles.statusBadge} ${busy ? styles.statusBadgeBusy : ''}`}>{statusLabel}</span>
      </div>

      {contextChips.length ? (
        <div className={styles.contextRow}>
          {contextChips.map((chip) => (
            <span key={chip} className={styles.contextChip}>
              {chip}
            </span>
          ))}
        </div>
      ) : null}

      {error ? (
        <div className={styles.error} role="alert">
          {error}
        </div>
      ) : null}

      <div className={styles.refineSurface}>
        <div className={styles.sectionLabel}>Refine the draft</div>
        <div className={styles.promptRow}>
          <input
            className={styles.promptInput}
            value={prompt}
            onChange={(event) => onPromptChange(event.target.value)}
            placeholder="Tell AI how to refine this draft..."
          />
          <button type="button" className={styles.submitButton} onClick={onSubmitPrompt} disabled={promptDisabled}>
            Apply refinement
          </button>
        </div>
        <div className={styles.quickActions}>
          {quickActions.map((action) => (
            <button
              key={action.label}
              type="button"
              className={styles.quickAction}
              onClick={() => onQuickAction(action.instruction)}
              disabled={busy}
            >
              {action.label}
            </button>
          ))}
        </div>
      </div>

      {suggestion ? (
        <article className={styles.suggestionCard}>
          <div className={styles.suggestionHeader}>
            <div>
              <div className={styles.sectionLabel}>Suggested revision</div>
              <div className={styles.suggestionInstruction}>{suggestion.instruction || 'Generated from this thread'}</div>
            </div>
            <span className={styles.reviewPill}>Review first</span>
          </div>
          <div className={styles.suggestionBody}>{suggestion.body}</div>
          <div className={styles.suggestionActions}>
            <button type="button" className={styles.primaryAction} onClick={onApplySuggestion}>
              Replace with AI revision
            </button>
            <button type="button" className={styles.secondaryAction} onClick={onDismissSuggestion}>
              Keep my draft
            </button>
          </div>
        </article>
      ) : null}
    </section>
  );
}
