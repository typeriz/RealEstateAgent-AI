export type MortgageScenarioInput = {
  homePrice: number;
  downPayment: number;
  annualRatePercent: number;
  termYears: number;
  annualTaxes: number;
  annualInsurance: number;
  monthlyPmi: number;
  monthlyHoa: number;
};

export function formatCurrency(value: number) {
  return new Intl.NumberFormat(typeof navigator === 'undefined' ? undefined : navigator.language, {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 0,
  }).format(Number.isFinite(value) ? value : 0);
}

export function formatPercent(value: number, digits = 1) {
  return `${(Number.isFinite(value) ? value : 0).toFixed(digits)}%`;
}

export function clampNumber(value: number, min = 0) {
  return Number.isFinite(value) ? Math.max(value, min) : min;
}

export function calculateLoanAmount(homePrice: number, downPayment: number) {
  return clampNumber(homePrice - downPayment);
}

export function calculateDownPaymentPercent(homePrice: number, downPayment: number) {
  if (homePrice <= 0) return 0;
  return (downPayment / homePrice) * 100;
}

export function calculateMonthlyPrincipalAndInterest(loanAmount: number, annualRatePercent: number, termYears: number) {
  const principal = clampNumber(loanAmount);
  const totalPayments = Math.max(termYears * 12, 1);
  const monthlyRate = annualRatePercent / 100 / 12;

  if (monthlyRate === 0) {
    return principal / totalPayments;
  }

  const factor = Math.pow(1 + monthlyRate, totalPayments);
  return principal * ((monthlyRate * factor) / (factor - 1));
}

export function estimateMortgageScenario(input: MortgageScenarioInput) {
  const loanAmount = calculateLoanAmount(input.homePrice, input.downPayment);
  const principalAndInterest = calculateMonthlyPrincipalAndInterest(loanAmount, input.annualRatePercent, input.termYears);
  const monthlyTaxes = clampNumber(input.annualTaxes) / 12;
  const monthlyInsurance = clampNumber(input.annualInsurance) / 12;
  const totalMonthlyPayment = principalAndInterest + monthlyTaxes + monthlyInsurance + clampNumber(input.monthlyPmi) + clampNumber(input.monthlyHoa);
  const totalPayments = input.termYears * 12;
  const totalInterest = principalAndInterest * totalPayments - loanAmount;

  return {
    loanAmount,
    downPaymentPercent: calculateDownPaymentPercent(input.homePrice, input.downPayment),
    principalAndInterest,
    totalMonthlyPayment,
    monthlyTaxes,
    monthlyInsurance,
    totalInterest,
  };
}

export function calculateDti(grossMonthlyIncome: number, monthlyDebtPayments: number, proposedHousingPayment: number) {
  if (grossMonthlyIncome <= 0) {
    return { frontEndRatio: 0, backEndRatio: 0, interpretation: 'Add monthly income to calculate DTI.' };
  }
  const frontEndRatio = (proposedHousingPayment / grossMonthlyIncome) * 100;
  const backEndRatio = ((monthlyDebtPayments + proposedHousingPayment) / grossMonthlyIncome) * 100;
  let interpretation = 'Strong affordability profile.';
  if (backEndRatio >= 43) interpretation = 'Higher DTI. Review compensating factors and product fit carefully.';
  else if (backEndRatio >= 36) interpretation = 'Moderate DTI. Likely workable, but structure matters.';
  return { frontEndRatio, backEndRatio, interpretation };
}

export function calculateLtv(propertyValue: number, loanAmount: number) {
  if (propertyValue <= 0) return { ltv: 0, band: 'Enter property value to calculate leverage.' };
  const ltv = (loanAmount / propertyValue) * 100;
  let band = 'Under 80%: typically strongest leverage profile.';
  if (ltv >= 95) band = 'High leverage: expect tighter overlays and insurance considerations.';
  else if (ltv >= 80) band = '80%+: mortgage insurance may apply depending on product.';
  return { ltv, band };
}

export function estimateClosingCosts(loanAmount: number, lowPercent: number, highPercent: number) {
  const low = loanAmount * (lowPercent / 100);
  const high = loanAmount * (highPercent / 100);
  return {
    low,
    mid: (low + high) / 2,
    high,
  };
}

export function compareLoanTerms(loanAmount: number, annualRatePercent: number) {
  const payment15 = calculateMonthlyPrincipalAndInterest(loanAmount, annualRatePercent, 15);
  const payment30 = calculateMonthlyPrincipalAndInterest(loanAmount, annualRatePercent, 30);
  return {
    payment15,
    payment30,
    totalInterest15: payment15 * 15 * 12 - loanAmount,
    totalInterest30: payment30 * 30 * 12 - loanAmount,
  };
}

export function compareArmProducts(
  loanAmount: number,
  rates: { fixed30: number; arm5: number; arm7: number; arm10: number },
) {
  const fixed30Payment = calculateMonthlyPrincipalAndInterest(loanAmount, rates.fixed30, 30);
  const arm5Payment = calculateMonthlyPrincipalAndInterest(loanAmount, rates.arm5, 30);
  const arm7Payment = calculateMonthlyPrincipalAndInterest(loanAmount, rates.arm7, 30);
  const arm10Payment = calculateMonthlyPrincipalAndInterest(loanAmount, rates.arm10, 30);

  return {
    fixed30: {
      rate: rates.fixed30,
      payment: fixed30Payment,
      introMonths: 360,
      introInterest: fixed30Payment * 30 * 12 - loanAmount,
    },
    arm5: {
      rate: rates.arm5,
      payment: arm5Payment,
      introMonths: 60,
      introInterest: arm5Payment * 60 - (loanAmount - amortizedBalance(loanAmount, rates.arm5, 30, 60)),
    },
    arm7: {
      rate: rates.arm7,
      payment: arm7Payment,
      introMonths: 84,
      introInterest: arm7Payment * 84 - (loanAmount - amortizedBalance(loanAmount, rates.arm7, 30, 84)),
    },
    arm10: {
      rate: rates.arm10,
      payment: arm10Payment,
      introMonths: 120,
      introInterest: arm10Payment * 120 - (loanAmount - amortizedBalance(loanAmount, rates.arm10, 30, 120)),
    },
  };
}

function amortizedBalance(loanAmount: number, annualRatePercent: number, termYears: number, paidMonths: number) {
  const monthlyPayment = calculateMonthlyPrincipalAndInterest(loanAmount, annualRatePercent, termYears);
  const monthlyRate = annualRatePercent / 100 / 12;
  if (monthlyRate === 0) {
    return Math.max(loanAmount - monthlyPayment * paidMonths, 0);
  }
  return (
    loanAmount * Math.pow(1 + monthlyRate, paidMonths) -
    monthlyPayment * ((Math.pow(1 + monthlyRate, paidMonths) - 1) / monthlyRate)
  );
}
