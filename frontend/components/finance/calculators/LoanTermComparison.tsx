import { compareLoanTerms, formatCurrency } from '@/lib/finance';

import styles from '../finance.module.css';

type Props = {
  loanAmount: number;
  annualRatePercent: number;
};

export default function LoanTermComparison({ loanAmount, annualRatePercent }: Props) {
  const comparison = compareLoanTerms(loanAmount, annualRatePercent);

  return (
    <section className={styles.referencePanel}>
      <div className={styles.panelHeader}>
        <div>
          <h2>15-Year vs. 30-Year</h2>
          <span>Use the same loan amount to frame payment and lifetime interest tradeoffs.</span>
        </div>
      </div>

      <div className={styles.comparisonGrid}>
        <article className={styles.comparisonCard}>
          <div className={styles.cardKicker}>15-Year</div>
          <h3 className={styles.comparisonTitle}>Faster payoff</h3>
          <div className={styles.comparisonValue}>{formatCurrency(comparison.payment15)} / mo</div>
          <div className={styles.resultNote}>Total interest: {formatCurrency(comparison.totalInterest15)}</div>
        </article>
        <article className={styles.comparisonCard}>
          <div className={styles.cardKicker}>30-Year</div>
          <h3 className={styles.comparisonTitle}>Lower monthly payment</h3>
          <div className={styles.comparisonValue}>{formatCurrency(comparison.payment30)} / mo</div>
          <div className={styles.resultNote}>Total interest: {formatCurrency(comparison.totalInterest30)}</div>
        </article>
      </div>
    </section>
  );
}
