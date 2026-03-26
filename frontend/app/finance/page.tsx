'use client';

import { useEffect, useMemo, useState } from 'react';

import FinanceHero from '@/components/finance/FinanceHero';
import MortgageGlossary from '@/components/finance/MortgageGlossary';
import MortgageProductCards from '@/components/finance/MortgageProductCards';
import QuickTips from '@/components/finance/QuickTips';
import ArmComparisonCalculator from '@/components/finance/calculators/ArmComparisonCalculator';
import ClosingCostCalculator from '@/components/finance/calculators/ClosingCostCalculator';
import DtiCalculator from '@/components/finance/calculators/DtiCalculator';
import LoanTermComparison from '@/components/finance/calculators/LoanTermComparison';
import LtvCalculator from '@/components/finance/calculators/LtvCalculator';
import MonthlyPaymentCalculator from '@/components/finance/calculators/MonthlyPaymentCalculator';
import styles from '@/components/finance/finance.module.css';
import { consumeAssistantWorkflow } from '@/lib/assistantWorkflow';
import { estimateMortgageScenario } from '@/lib/finance';

type CalculatorTab = 'monthly' | 'dti' | 'ltv' | 'closing';

export default function FinancePage() {
  const [activeTab, setActiveTab] = useState<CalculatorTab>('monthly');
  const [mortgage, setMortgage] = useState({
    homePrice: 825000,
    downPayment: 82500,
    annualRatePercent: 6.625,
    termYears: 30,
    annualTaxes: 9600,
    annualInsurance: 1800,
    monthlyPmi: 185,
    monthlyHoa: 140,
  });
  const [dti, setDti] = useState({ income: 14500, debts: 850, housing: 4200 });
  const [ltv, setLtv] = useState({ propertyValue: 825000, loanAmount: 742500 });
  const [closingCosts, setClosingCosts] = useState({ loanAmount: 742500, lowPercent: 2, highPercent: 5 });
  const [armRates, setArmRates] = useState({
    fixed30: 6.625,
    arm5: 5.875,
    arm7: 6.05,
    arm10: 6.2,
  });

  const mortgageSummary = useMemo(() => estimateMortgageScenario(mortgage), [mortgage]);

  useEffect(() => {
    setLtv((current) => ({ ...current, propertyValue: mortgage.homePrice, loanAmount: mortgageSummary.loanAmount }));
    setClosingCosts((current) => ({ ...current, loanAmount: mortgageSummary.loanAmount }));
  }, [mortgage.homePrice, mortgageSummary.loanAmount]);

  useEffect(() => {
    const workflow = consumeAssistantWorkflow();
    if (!workflow) {
      return;
    }
    if (workflow.type === 'finance.mortgage') {
      setActiveTab('monthly');
      setMortgage((current) => ({
        ...current,
        homePrice: workflow.home_price ?? current.homePrice,
        downPayment: workflow.down_payment ?? current.downPayment,
        annualRatePercent: workflow.annual_rate_percent ?? current.annualRatePercent,
        termYears: workflow.term_years ?? current.termYears,
        annualTaxes: workflow.annual_taxes ?? current.annualTaxes,
        annualInsurance: workflow.annual_insurance ?? current.annualInsurance,
        monthlyPmi: workflow.monthly_pmi ?? current.monthlyPmi,
        monthlyHoa: workflow.monthly_hoa ?? current.monthlyHoa,
      }));
      setArmRates((current) => ({
        ...current,
        fixed30: workflow.fixed30_rate ?? workflow.annual_rate_percent ?? current.fixed30,
        arm5: workflow.arm5_rate ?? current.arm5,
        arm7: workflow.arm7_rate ?? current.arm7,
        arm10: workflow.arm10_rate ?? current.arm10,
      }));
      return;
    }
    if (workflow.type === 'finance.affordability') {
      setActiveTab('dti');
      setDti((current) => ({
        ...current,
        income: workflow.gross_monthly_income ?? current.income,
        debts: workflow.monthly_debt_payments ?? current.debts,
        housing: workflow.proposed_housing_payment ?? current.housing,
      }));
      return;
    }
    if (workflow.type === 'finance.ltv') {
      setActiveTab('ltv');
      setLtv((current) => ({
        ...current,
        propertyValue: workflow.property_value ?? current.propertyValue,
        loanAmount: workflow.loan_amount ?? current.loanAmount,
      }));
      return;
    }
    if (workflow.type === 'finance.closing') {
      setActiveTab('closing');
      setClosingCosts((current) => ({
        ...current,
        loanAmount: workflow.loan_amount ?? current.loanAmount,
        lowPercent: workflow.low_percent ?? current.lowPercent,
        highPercent: workflow.high_percent ?? current.highPercent,
      }));
    }
  }, []);

  return (
    <main className={styles.page}>
      <FinanceHero />

      <section className={styles.layout}>
        <div className={styles.stack}>
          <section className={styles.calculatorPanel}>
            <div className={styles.panelHeader}>
              <div>
                <h2>Interactive Calculators</h2>
                <span>Live estimates for payment, leverage, affordability, and closing cost conversations.</span>
              </div>
            </div>

            <div className={styles.calculatorTabs}>
              {[
                ['monthly', 'Monthly Payment'],
                ['dti', 'Affordability / DTI'],
                ['ltv', 'LTV'],
                ['closing', 'Closing Costs'],
              ].map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  className={activeTab === value ? styles.tabActive : styles.tabButton}
                  onClick={() => setActiveTab(value as CalculatorTab)}
                >
                  {label}
                </button>
              ))}
            </div>

            <div className={styles.calculatorCard}>
              {activeTab === 'monthly' ? <MonthlyPaymentCalculator values={mortgage} onChange={setMortgage} /> : null}
              {activeTab === 'dti' ? <DtiCalculator income={dti.income} debts={dti.debts} housing={dti.housing} onChange={setDti} /> : null}
              {activeTab === 'ltv' ? <LtvCalculator propertyValue={ltv.propertyValue} loanAmount={ltv.loanAmount} onChange={setLtv} /> : null}
              {activeTab === 'closing' ? <ClosingCostCalculator loanAmount={closingCosts.loanAmount} lowPercent={closingCosts.lowPercent} highPercent={closingCosts.highPercent} onChange={setClosingCosts} /> : null}
            </div>
          </section>

          <LoanTermComparison loanAmount={mortgageSummary.loanAmount} annualRatePercent={mortgage.annualRatePercent} />
          <details className={styles.referencePanel}>
            <summary className={styles.panelHeader}>
              <div>
                <h2>More finance tools</h2>
                <span>ARM comparisons, product positioning, and glossary references.</span>
              </div>
            </summary>
            <div className={styles.stack}>
              <ArmComparisonCalculator loanAmount={mortgageSummary.loanAmount} rates={armRates} onChange={setArmRates} />
              <MortgageProductCards />
              <MortgageGlossary />
            </div>
          </details>
        </div>
      </section>

      <details className={styles.referencePanel}>
        <summary className={styles.panelHeader}>
          <div>
            <h2>Quick tips</h2>
            <span>Conversation coaching and decision support when you need it.</span>
          </div>
        </summary>
        <QuickTips />
      </details>
    </main>
  );
}
