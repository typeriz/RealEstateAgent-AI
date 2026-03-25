import { compareArmProducts, formatCurrency, formatPercent } from '@/lib/finance';

import styles from '../finance.module.css';

type Props = {
  loanAmount: number;
  rates: { fixed30: number; arm5: number; arm7: number; arm10: number };
  onChange: (next: { fixed30: number; arm5: number; arm7: number; arm10: number }) => void;
};

export default function ArmComparisonCalculator({ loanAmount, rates, onChange }: Props) {
  const result = compareArmProducts(loanAmount, rates);

  return (
    <section className={styles.referencePanel}>
      <div className={styles.panelHeader}>
        <div>
          <h2>30-Year Fixed vs. ARM Options</h2>
          <span>Compare the 30-year fixed payment against 5-year, 7-year, and 10-year ARM intro periods on the same loan amount.</span>
        </div>
      </div>

      <div className={styles.formGrid}>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>30-Year Fixed Rate %</span>
          <input className={styles.input} type="number" step="0.01" value={rates.fixed30} onChange={(event) => onChange({ ...rates, fixed30: Number(event.target.value) })} />
        </label>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>5/1 ARM Rate %</span>
          <input className={styles.input} type="number" step="0.01" value={rates.arm5} onChange={(event) => onChange({ ...rates, arm5: Number(event.target.value) })} />
        </label>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>7/1 ARM Rate %</span>
          <input className={styles.input} type="number" step="0.01" value={rates.arm7} onChange={(event) => onChange({ ...rates, arm7: Number(event.target.value) })} />
        </label>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>10/1 ARM Rate %</span>
          <input className={styles.input} type="number" step="0.01" value={rates.arm10} onChange={(event) => onChange({ ...rates, arm10: Number(event.target.value) })} />
        </label>
      </div>

      <div className={styles.comparisonGrid}>
        <article className={styles.comparisonCard}>
          <div className={styles.cardKicker}>30-Year Fixed</div>
          <h3 className={styles.comparisonTitle}>Long-term consistency</h3>
          <div className={styles.comparisonValue}>{formatCurrency(result.fixed30.payment)} / mo</div>
          <div className={styles.resultNote}>Rate: {formatPercent(result.fixed30.rate, 3)}</div>
          <div className={styles.resultNote}>Lifetime interest: {formatCurrency(result.fixed30.introInterest)}</div>
        </article>
        <article className={styles.comparisonCard}>
          <div className={styles.cardKicker}>5-Year ARM</div>
          <h3 className={styles.comparisonTitle}>Lowest intro payment window</h3>
          <div className={styles.comparisonValue}>{formatCurrency(result.arm5.payment)} / mo</div>
          <div className={styles.resultNote}>Rate: {formatPercent(result.arm5.rate, 3)}</div>
          <div className={styles.resultNote}>Estimated interest during first 5 years: {formatCurrency(result.arm5.introInterest)}</div>
        </article>
        <article className={styles.comparisonCard}>
          <div className={styles.cardKicker}>7-Year ARM</div>
          <h3 className={styles.comparisonTitle}>Mid-range fixed window</h3>
          <div className={styles.comparisonValue}>{formatCurrency(result.arm7.payment)} / mo</div>
          <div className={styles.resultNote}>Rate: {formatPercent(result.arm7.rate, 3)}</div>
          <div className={styles.resultNote}>Estimated interest during first 7 years: {formatCurrency(result.arm7.introInterest)}</div>
        </article>
        <article className={styles.comparisonCard}>
          <div className={styles.cardKicker}>10-Year ARM</div>
          <h3 className={styles.comparisonTitle}>Longer fixed intro period</h3>
          <div className={styles.comparisonValue}>{formatCurrency(result.arm10.payment)} / mo</div>
          <div className={styles.resultNote}>Rate: {formatPercent(result.arm10.rate, 3)}</div>
          <div className={styles.resultNote}>Estimated interest during first 10 years: {formatCurrency(result.arm10.introInterest)}</div>
        </article>
      </div>
    </section>
  );
}
