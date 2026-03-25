export const mortgageProducts = [
  {
    name: 'Fixed-Rate Mortgage (FRM)',
    bestFor: 'Stable long-term ownership',
    downPayment: 'Often 3% to 20%+',
    useCase: 'Clients who want predictable principal and interest over 15 or 30 years.',
    description: 'Interest rate remains the same for the entire term (usually 15 or 30 years). Ideal for long-term owners wanting consistent payments.',
  },
  {
    name: 'Adjustable-Rate Mortgage (ARM)',
    bestFor: 'Shorter holding periods',
    downPayment: 'Varies by lender and structure',
    useCase: 'Buyers seeking lower initial payments and planning to move or refinance before resets matter.',
    description: 'Lower initial interest rate, which changes periodically based on market indexes, leading to potential future payment shifts.',
  },
  {
    name: 'FHA Loan',
    bestFor: 'Lower credit / lower down payment',
    downPayment: 'As low as 3.5%',
    useCase: 'First-time or credit-rebuilding borrowers who need flexible qualification.',
    description: 'Backed by the Federal Housing Administration. Good for lower credit scores (down to 500-580) and lower down payments (as low as 3.5%).',
  },
  {
    name: 'VA Loan',
    bestFor: 'Eligible veterans and service members',
    downPayment: '0% in many cases',
    useCase: 'Qualified military borrowers who want zero-down financing without PMI.',
    description: 'For veterans and service members. Requires no down payment and no private mortgage insurance (PMI).',
  },
  {
    name: 'USDA Loan',
    bestFor: 'Rural and suburban buyers',
    downPayment: 'Often 0%',
    useCase: 'Income-qualified borrowers purchasing in eligible geographic areas.',
    description: 'For rural/suburban homebuyers. Often requires zero down payment and has income eligibility limits.',
  },
  {
    name: 'Conventional Loan',
    bestFor: 'Stronger credit borrowers',
    downPayment: 'Typically 3% to 5% minimum',
    useCase: 'Borrowers who want broad product flexibility and no government insurance structure.',
    description: 'Not insured by the government; typically requires higher credit scores and at least 3%–5% down.',
  },
  {
    name: 'Jumbo Loan',
    bestFor: 'High-balance purchases',
    downPayment: 'Often 10% to 20%+',
    useCase: 'Luxury or high-cost-market clients financing above conforming loan limits.',
    description: 'Used for financing homes that exceed conventional loan limits set by Fannie Mae/Freddie Mac.',
  },
] as const;

export const glossaryTerms = [
  {
    term: 'LTV',
    label: 'Loan-to-Value',
    body: "Percentage of the home's value borrowed. Lenders prefer lower LTV (80% or less to avoid PMI).",
  },
  {
    term: 'DTI',
    label: 'Debt-to-Income',
    body: 'Ratio of monthly debt payments to gross monthly income, used to determine affordability.',
  },
  {
    term: 'PMI / MIP',
    label: 'Mortgage Insurance',
    body: 'Insurance protecting lenders if the borrower defaults, usually required with less than 20% down.',
  },
  {
    term: 'APR',
    label: 'Annual Percentage Rate',
    body: 'The total cost of borrowing, including interest and fees, expressed as a percentage.',
  },
  {
    term: 'Closing Costs',
    label: 'Settlement Fees',
    body: 'Fees paid at closing, generally 2%–5% of the loan amount.',
  },
] as const;

export const quickTips = [
  {
    title: '15-year vs. 30-year',
    body: '15-year loans have higher monthly payments but lower total interest paid; 30-year loans offer lower monthly payments.',
  },
  {
    title: '80-10-10 Financing',
    body: 'A strategy using a 10% down payment, a 10% second mortgage, and an 80% first mortgage to avoid PMI.',
  },
  {
    title: 'Rate Lock',
    body: 'Locks in an interest rate for a specific period to protect against market changes.',
  },
] as const;
