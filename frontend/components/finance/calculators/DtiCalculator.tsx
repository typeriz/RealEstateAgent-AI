import { calculateDti, formatPercent } from '@/lib/finance';

import styles from '../finance.module.css';

type Props = {
  income: number;
  debts: number;
  housing: number;
  onChange: (next: { income: number; debts: number; housing: number }) => void;
};

export default function DtiCalculator({ income, debts, housing, onChange }: Props) {
  const result = calculateDti(income, debts, housing);

  return (
    <div className={styles.calculatorGrid}>
      <div className={styles.formGrid}>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>Gross Monthly Income</span>
          <input className={styles.input} type="number" value={income} onChange={(event) => onChange({ income: Number(event.target.value), debts, housing })} />
        </label>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>Monthly Debt Payments</span>
          <input className={styles.input} type="number" value={debts} onChange={(event) => onChange({ income, debts: Number(event.target.value), housing })} />
        </label>
        <label className={`${styles.field} ${styles.fieldWide}`}>
          <span className={styles.fieldLabel}>Proposed Housing Payment</span>
          <input className={styles.input} type="number" value={housing} onChange={(event) => onChange({ income, debts, housing: Number(event.target.value) })} />
        </label>
      </div>

      <div className={styles.resultStack}>
        <article className={styles.resultCard}>
          <span className={styles.resultLabel}>Front-End Ratio</span>
          <strong className={styles.resultValue}>{formatPercent(result.frontEndRatio)}</strong>
        </article>
        <article className={styles.resultCard}>
          <span className={styles.resultLabel}>Back-End DTI</span>
          <strong className={styles.resultValue}>{formatPercent(result.backEndRatio)}</strong>
        </article>
        <article className={styles.resultCard}>
          <span className={styles.resultLabel}>Interpretation</span>
          <div className={styles.resultNote}>{result.interpretation}</div>
        </article>
      </div>
    </div>
  );
}
