import { estimateMortgageScenario, formatCurrency, formatPercent, type MortgageScenarioInput } from '@/lib/finance';

import styles from '../finance.module.css';

type Props = {
  values: MortgageScenarioInput;
  onChange: (next: MortgageScenarioInput) => void;
};

export default function MonthlyPaymentCalculator({ values, onChange }: Props) {
  const result = estimateMortgageScenario(values);

  return (
    <div className={styles.calculatorGrid}>
      <div className={styles.formGrid}>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>Home Price</span>
          <input className={styles.input} type="number" value={values.homePrice} onChange={(event) => onChange({ ...values, homePrice: Number(event.target.value) })} />
        </label>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>Down Payment</span>
          <input className={styles.input} type="number" value={values.downPayment} onChange={(event) => onChange({ ...values, downPayment: Number(event.target.value) })} />
        </label>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>Interest Rate %</span>
          <input className={styles.input} type="number" step="0.01" value={values.annualRatePercent} onChange={(event) => onChange({ ...values, annualRatePercent: Number(event.target.value) })} />
        </label>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>Loan Term</span>
          <select className={styles.select} value={values.termYears} onChange={(event) => onChange({ ...values, termYears: Number(event.target.value) })}>
            <option value={15}>15 years</option>
            <option value={20}>20 years</option>
            <option value={30}>30 years</option>
          </select>
        </label>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>Property Taxes / Year</span>
          <input className={styles.input} type="number" value={values.annualTaxes} onChange={(event) => onChange({ ...values, annualTaxes: Number(event.target.value) })} />
        </label>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>Insurance / Year</span>
          <input className={styles.input} type="number" value={values.annualInsurance} onChange={(event) => onChange({ ...values, annualInsurance: Number(event.target.value) })} />
        </label>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>PMI / MIP Monthly</span>
          <input className={styles.input} type="number" value={values.monthlyPmi} onChange={(event) => onChange({ ...values, monthlyPmi: Number(event.target.value) })} />
        </label>
        <label className={styles.field}>
          <span className={styles.fieldLabel}>HOA Monthly</span>
          <input className={styles.input} type="number" value={values.monthlyHoa} onChange={(event) => onChange({ ...values, monthlyHoa: Number(event.target.value) })} />
        </label>
      </div>

      <div className={styles.resultStack}>
        <article className={styles.resultCard}>
          <span className={styles.resultLabel}>Principal + Interest</span>
          <strong className={styles.resultValue}>{formatCurrency(result.principalAndInterest)}</strong>
        </article>
        <article className={styles.resultCard}>
          <span className={styles.resultLabel}>Total Monthly Payment</span>
          <strong className={styles.resultValue}>{formatCurrency(result.totalMonthlyPayment)}</strong>
          <div className={styles.resultNote}>Includes taxes, insurance, PMI/MIP, and HOA assumptions.</div>
        </article>
        <article className={styles.resultCard}>
          <span className={styles.resultLabel}>Loan Amount</span>
          <strong className={styles.resultValue}>{formatCurrency(result.loanAmount)}</strong>
          <div className={styles.resultNote}>Down payment is {formatPercent(result.downPaymentPercent)} of purchase price.</div>
        </article>
        <article className={styles.resultCard}>
          <span className={styles.resultLabel}>Amortization Snapshot</span>
          <strong className={styles.resultValue}>{formatCurrency(result.totalInterest)}</strong>
          <div className={styles.resultNote}>Estimated total interest over the selected term.</div>
        </article>
      </div>
    </div>
  );
}
