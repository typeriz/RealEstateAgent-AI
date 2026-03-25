import { calculateLtv, formatPercent } from '@/lib/finance';

import styles from '../finance.module.css';

type Props = {
  propertyValue: number;
  loanAmount: number;
  onChange: (next: { propertyValue: number; loanAmount: number }) => void;
};

export default function LtvCalculator({ propertyValue, loanAmount, onChange }: Props) {
  const result = calculateLtv(propertyValue, loanAmount);
  const bandClass = result.ltv >= 95 ? styles.bandRisk : result.ltv >= 80 ? styles.bandWarn : styles.bandGood;

  return (
    <div className={styles.calculatorGrid}>
      <div className={styles.formGrid}>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>Property Value</span>
          <input className={styles.input} type="number" value={propertyValue} onChange={(event) => onChange({ propertyValue: Number(event.target.value), loanAmount })} />
        </label>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>Loan Amount</span>
          <input className={styles.input} type="number" value={loanAmount} onChange={(event) => onChange({ propertyValue, loanAmount: Number(event.target.value) })} />
        </label>
      </div>

      <div className={styles.resultStack}>
        <article className={styles.resultCard}>
          <span className={styles.resultLabel}>LTV</span>
          <strong className={styles.resultValue}>{formatPercent(result.ltv)}</strong>
        </article>
        <article className={styles.resultCard}>
          <span className={styles.resultLabel}>Leverage Band</span>
          <div className={bandClass}>{result.ltv >= 95 ? 'High leverage' : result.ltv >= 80 ? '80%+' : 'Under 80%'}</div>
          <div className={styles.resultNote}>{result.band}</div>
        </article>
      </div>
    </div>
  );
}
