import styles from './CommandCenter.module.css';

const prompts = [
  'Draft a follow-up email to this lead',
  'Summarize this listing packet',
  'Create tasks from this transaction document',
  'Review this property photo and suggest marketing copy',
  'What should I send this buyer after the showing?',
  'Extract key dates from this PDF',
];

type Props = {
  onSelect: (prompt: string) => void;
};

export default function EmptyStatePrompts({ onSelect }: Props) {
  return (
    <div className={styles.emptyShell}>
      <div className={styles.emptyIntro}>
        <div className={styles.eyebrow}>Assistant-first workflow</div>
        <h2 className={styles.emptyHeading}>Upload documents, ask follow-up questions, and let the assistant turn them into next moves.</h2>
        <p className={styles.emptyBody}>
          This is the permanent home for your in-app assistant. Use it to draft, extract, summarize, route, and prep work across listings, leads, mail, calendar, and finance.
        </p>
      </div>

      <div className={styles.emptyPrompts}>
        {prompts.map((prompt) => (
          <button key={prompt} type="button" className={styles.emptyPrompt} onClick={() => onSelect(prompt)}>
            <strong>{prompt}</strong>
            <span className={styles.helperText}>Start from this prompt</span>
          </button>
        ))}
      </div>
    </div>
  );
}
