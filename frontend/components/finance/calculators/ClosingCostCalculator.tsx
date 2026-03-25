import { estimateClosingCosts, formatCurrency } from '@/lib/finance';

import styles from '../finance.module.css';

type Props = {
  loanAmount: number;
  lowPercent: number;
  highPercent: number;
  onChange: (next: { loanAmount: number; lowPercent: number; highPercent: number }) => void;
};

export default function ClosingCostCalculator({ loanAmount, lowPercent, highPercent, onChange }: Props) {
  const result = estimateClosingCosts(loanAmount, lowPercent, highPercent);

  return (
    <div className={styles.calculatorGrid}>
      <div className={styles.formGrid}>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>Loan Amount</span>
          <input className={styles.input} type="number" value={loanAmount} onChange={(event) => onChange({ loanAmount: Number(event.target.value), lowPercent, highPercent })} />
        </label>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>Low %</span>
          <input className={styles.input} type="number" step="0.1" value={lowPercent} onChange={(event) => onChange({ loanAmount, lowPercent: Number(event.target.value), highPercent })} />
        </label>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>High %</span>
          <input className={styles.input} type="number" step="0.1" value={highPercent} onChange={(event) => onChange({ loanAmount, lowPercent, highPercent: Number(event.target.value) })} />
        </label>
      </div>

      <div className={styles.resultStack}>
        <article className={styles.resultCard}>
          <span className={styles.resultLabel}>Low Estimate</span>
          <strong className={styles.resultValue}>{formatCurrency(result.low)}</strong>
        </article>
        <article className={styles.resultCard}>
          <span className={styles.resultLabel}>Mid Estimate</span>
          <strong className={styles.resultValue}>{formatCurrency(result.mid)}</strong>
        </article>
        <article className={styles.resultCard}>
          <span className={styles.resultLabel}>High Estimate</span>
          <strong className={styles.resultValue}>{formatCurrency(result.high)}</strong>
        </article>
      </div>
    </div>
  );
}
