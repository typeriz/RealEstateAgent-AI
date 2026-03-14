'use client';

import { useEffect, useMemo, useState } from 'react';

const requiredFields = [
  'Address',
  'Price',
  'Beds',
  'Baths',
  'Square footage',
  'Neighborhood highlights',
  'Upgrades',
  'HOA information',
];

const sectionStyle: React.CSSProperties = {
  marginTop: 32,
  padding: 24,
  border: '1px solid #d9e0ea',
  borderRadius: 16,
  backgroundColor: '#ffffff',
  boxShadow: '0 10px 30px rgba(15, 23, 42, 0.05)',
};

const inputStyle: React.CSSProperties = {
  display: 'block',
  width: '100%',
  marginTop: 6,
  padding: '10px 12px',
  borderRadius: 8,
  border: '1px solid #cbd5e1',
  fontSize: 14,
  fontFamily: 'inherit',
  boxSizing: 'border-box',
};

const buttonStyle: React.CSSProperties = {
  marginTop: 20,
  padding: '12px 24px',
  backgroundColor: '#2563eb',
  color: 'white',
  border: 'none',
  borderRadius: 8,
  cursor: 'pointer',
  fontWeight: 600,
};

type HealthResponse = { status: string };

type ListingOutput = {
  headline: string;
  mls_description: string;
  social_version: string;
  luxury_version?: string | null;
  compliance_notes: string[];
  verification_checklist: string[];
};

type LeadOutput = { reply: string };

type InvestmentOutput = {
  property_analysis: {
    property_price: number;
    rent_estimate: number;
    expenses: number;
    financing_terms: {
      down_payment: number;
      loan_term: number;
      interest_rate: number;
    };
  };
  analysis_results: {
    cap_rate: number;
    cash_flow: number;
    cash_on_cash_return: number;
    roi: number;
    monthly_mortgage_payment?: number;
    net_operating_income?: number;
  };
  investment_summary: string;
  recommendations: string[];
};

function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';
  return configured.endsWith('/api') ? configured : `${configured}/api`;
}

async function getHealth(): Promise<HealthResponse> {
  const apiBaseUrl = getApiBaseUrl();
  const rootUrl = apiBaseUrl.replace(/\/api$/, '');
  const response = await fetch(`${rootUrl}/api/health`, { cache: 'no-store' });

  if (!response.ok) {
    throw new Error('Health check failed');
  }

  return response.json();
}

function splitLines(value: FormDataEntryValue | null): string[] {
  return String(value || '')
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean);
}

function formatCurrency(value: number): string {
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(value);
}

export default function WorkspacePage() {
  const apiBaseUrl = useMemo(() => getApiBaseUrl(), []);
  const [health, setHealth] = useState<HealthResponse>({ status: 'loading' });
  const [listingOutput, setListingOutput] = useState<ListingOutput | null>(null);
  const [leadOutput, setLeadOutput] = useState<LeadOutput | null>(null);
  const [investmentOutput, setInvestmentOutput] = useState<InvestmentOutput | null>(null);
  const [listingLoading, setListingLoading] = useState(false);
  const [leadLoading, setLeadLoading] = useState(false);
  const [investmentLoading, setInvestmentLoading] = useState(false);
  const [listingError, setListingError] = useState<string | null>(null);
  const [leadError, setLeadError] = useState<string | null>(null);
  const [investmentError, setInvestmentError] = useState<string | null>(null);

  useEffect(() => {
    getHealth()
      .then(setHealth)
      .catch(() => setHealth({ status: 'offline' }));
  }, []);

  const handleGenerateListing = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setListingLoading(true);
    setListingError(null);

    const formData = new FormData(e.currentTarget);
    const requestData = {
      address: String(formData.get('address') || ''),
      price: Number(formData.get('price')),
      property_type: String(formData.get('propertyType') || 'Single-family home'),
      bedrooms: Number(formData.get('beds')),
      bathrooms: Number(formData.get('baths')),
      square_feet: Number(formData.get('sqft')),
      city: String(formData.get('city') || ''),
      neighborhood: String(formData.get('neighborhood') || ''),
      neighborhood_highlights: splitLines(formData.get('neighborhoodHighlights')),
      upgrades: splitLines(formData.get('upgrades')),
      hoa_information: String(formData.get('hoaInfo') || ''),
      features: splitLines(formData.get('features')),
      tone: String(formData.get('tone') || 'modern, confident, warm'),
    };

    try {
      const response = await fetch(`${apiBaseUrl}/listings/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(requestData),
      });

      if (!response.ok) {
        throw new Error(await response.text());
      }

      const result: ListingOutput = await response.json();
      setListingOutput(result);
    } catch (error) {
      setListingError(error instanceof Error ? error.message : 'Failed to generate listing');
    } finally {
      setListingLoading(false);
    }
  };

  const handleGenerateLeadReply = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setLeadLoading(true);
    setLeadError(null);

    const formData = new FormData(e.currentTarget);
    const requestData = {
      lead_name: String(formData.get('leadName') || ''),
      lead_message: String(formData.get('leadMessage') || ''),
      property_address: String(formData.get('propertyAddress') || ''),
      agent_name: String(formData.get('agentName') || ''),
    };

    try {
      const response = await fetch(`${apiBaseUrl}/leads/reply`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(requestData),
      });

      if (!response.ok) {
        throw new Error(await response.text());
      }

      const result: LeadOutput = await response.json();
      setLeadOutput(result);
    } catch (error) {
      setLeadError(error instanceof Error ? error.message : 'Failed to generate lead reply');
    } finally {
      setLeadLoading(false);
    }
  };

  const handleGenerateInvestmentAnalysis = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setInvestmentLoading(true);
    setInvestmentError(null);

    const formData = new FormData(e.currentTarget);
    const requestData = {
      property_price: Number(formData.get('investmentPrice')),
      rent_estimate: Number(formData.get('rentEstimate')),
      expenses: Number(formData.get('expenses')),
      financing_terms: {
        down_payment: Number(formData.get('downPayment')),
        loan_term: Number(formData.get('loanTerm')),
        interest_rate: Number(formData.get('interestRate')),
      },
    };

    try {
      const response = await fetch(`${apiBaseUrl}/investments/analyze`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(requestData),
      });

      if (!response.ok) {
        throw new Error(await response.text());
      }

      const result: InvestmentOutput = await response.json();
      setInvestmentOutput(result);
    } catch (error) {
      setInvestmentError(error instanceof Error ? error.message : 'Failed to analyze investment');
    } finally {
      setInvestmentLoading(false);
    }
  };

  return (
    <main style={{ fontFamily: 'Inter, Arial, sans-serif', padding: 32, maxWidth: 1100, margin: '0 auto', background: '#f8fafc', minHeight: '100vh' }}>
      <h1 style={{ marginBottom: 8 }}>Agent workspace</h1>
      <p style={{ color: '#475569' }}>
        Current backend status: <strong>{health.status}</strong>
      </p>

      <section style={sectionStyle}>
        <h2>MLS Listing Generator</h2>
        <p>Required inputs for California-safe MLS drafting:</p>
        <ul>
          {requiredFields.map((field) => <li key={field}>{field}</li>)}
        </ul>

        <form onSubmit={handleGenerateListing} style={{ marginTop: 20 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 16 }}>
            <label>Address<input name="address" style={inputStyle} placeholder="123 Main St, Los Angeles, CA" required /></label>
            <label>Price<input name="price" type="number" style={inputStyle} placeholder="1250000" required /></label>
            <label>Property Type<input name="propertyType" style={inputStyle} defaultValue="Single-family home" /></label>
            <label>City<input name="city" style={inputStyle} placeholder="Los Angeles" required /></label>
            <label>Beds<input name="beds" type="number" style={inputStyle} placeholder="3" required /></label>
            <label>Baths<input name="baths" type="number" step="0.5" style={inputStyle} placeholder="2.5" required /></label>
            <label>Square footage<input name="sqft" type="number" style={inputStyle} placeholder="1850" required /></label>
            <label>Neighborhood<input name="neighborhood" style={inputStyle} placeholder="Westwood" required /></label>
            <label>Tone<select name="tone" style={inputStyle}>
              <option value="modern, confident, warm">Modern & Warm</option>
              <option value="luxury, sophisticated, elegant">Luxury & Sophisticated</option>
              <option value="casual, friendly, approachable">Casual & Friendly</option>
            </select></label>
          </div>

          <div style={{ marginTop: 16, display: 'grid', gap: 16 }}>
            <label>Neighborhood highlights<textarea name="neighborhoodHighlights" style={{ ...inputStyle, minHeight: 96 }} placeholder="Walkability&#10;Dining&#10;Parks" required /></label>
            <label>Upgrades<textarea name="upgrades" style={{ ...inputStyle, minHeight: 96 }} placeholder="New kitchen&#10;Updated roof&#10;EV charger" required /></label>
            <label>HOA information<textarea name="hoaInfo" style={{ ...inputStyle, minHeight: 96 }} placeholder="HOA dues, amenities, rules, transfer fees" required /></label>
            <label>Features<textarea name="features" style={{ ...inputStyle, minHeight: 96 }} placeholder="Pool&#10;Garage&#10;Fireplace" /></label>
          </div>

          <button type="submit" disabled={listingLoading} style={{ ...buttonStyle, opacity: listingLoading ? 0.7 : 1 }}>
            {listingLoading ? 'Generating...' : 'Generate MLS Listing'}
          </button>
          {listingError ? <p style={{ color: '#b91c1c', marginTop: 12 }}>{listingError}</p> : null}
        </form>

        {listingOutput && (
          <div style={{ marginTop: 32, display: 'grid', gap: 16 }}>
            <div style={sectionStyle}>
              <h3 style={{ marginTop: 0 }}>{listingOutput.headline}</h3>
              <h4>MLS Description</h4>
              <p>{listingOutput.mls_description}</p>
              <h4>Social Media Version</h4>
              <p>{listingOutput.social_version}</p>
              {listingOutput.luxury_version ? (
                <>
                  <h4>Luxury Version</h4>
                  <p>{listingOutput.luxury_version}</p>
                </>
              ) : null}
            </div>
            <div style={sectionStyle}>
              <h4>Compliance Notes</h4>
              <ul>{listingOutput.compliance_notes.map((note) => <li key={note}>{note}</li>)}</ul>
              <h4>Verification Checklist</h4>
              <ul>{listingOutput.verification_checklist.map((item) => <li key={item}>{item}</li>)}</ul>
            </div>
          </div>
        )}
      </section>

      <section style={sectionStyle}>
        <h2>Lead Reply Writer</h2>
        <p>Generate a professional, copy-paste-ready reply to an inbound lead.</p>
        <form onSubmit={handleGenerateLeadReply} style={{ marginTop: 20 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 16 }}>
            <label>Lead Name<input name="leadName" style={inputStyle} placeholder="Jordan Lee" required /></label>
            <label>Property Address<input name="propertyAddress" style={inputStyle} placeholder="123 Main St, Los Angeles, CA" required /></label>
            <label style={{ gridColumn: '1 / -1' }}>Agent Name<input name="agentName" style={inputStyle} placeholder="Riz" defaultValue="Riz" required /></label>
          </div>
          <div style={{ marginTop: 16 }}>
            <label>Lead Message<textarea name="leadMessage" style={{ ...inputStyle, minHeight: 120 }} placeholder="I'm interested in this property and would like to schedule a showing." required /></label>
          </div>
          <button type="submit" disabled={leadLoading} style={{ ...buttonStyle, opacity: leadLoading ? 0.7 : 1 }}>
            {leadLoading ? 'Generating...' : 'Generate Lead Reply'}
          </button>
          {leadError ? <p style={{ color: '#b91c1c', marginTop: 12 }}>{leadError}</p> : null}
        </form>
        {leadOutput && (
          <div style={{ marginTop: 24, ...sectionStyle }}>
            <h3 style={{ marginTop: 0 }}>Generated Reply</h3>
            <p>{leadOutput.reply}</p>
          </div>
        )}
      </section>

      <section style={sectionStyle}>
        <h2>Investment Analyzer</h2>
        <p>Calculate cap rate, cash flow, cash-on-cash return, and ROI from a deal scenario.</p>
        <form onSubmit={handleGenerateInvestmentAnalysis} style={{ marginTop: 20 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 16 }}>
            <label>Property Price<input name="investmentPrice" type="number" style={inputStyle} placeholder="500000" required /></label>
            <label>Rent Estimate (monthly)<input name="rentEstimate" type="number" style={inputStyle} placeholder="3000" required /></label>
            <label>Expenses (monthly)<input name="expenses" type="number" style={inputStyle} placeholder="1200" required /></label>
            <label>Down Payment<input name="downPayment" type="number" style={inputStyle} placeholder="100000" required /></label>
            <label>Loan Term (years)<input name="loanTerm" type="number" style={inputStyle} defaultValue="30" required /></label>
            <label>Interest Rate (%)<input name="interestRate" type="number" step="0.1" style={inputStyle} defaultValue="6.5" required /></label>
          </div>
          <button type="submit" disabled={investmentLoading} style={{ ...buttonStyle, opacity: investmentLoading ? 0.7 : 1 }}>
            {investmentLoading ? 'Analyzing...' : 'Analyze Investment'}
          </button>
          {investmentError ? <p style={{ color: '#b91c1c', marginTop: 12 }}>{investmentError}</p> : null}
        </form>
        {investmentOutput && (
          <div style={{ marginTop: 24, display: 'grid', gap: 16 }}>
            <div style={sectionStyle}>
              <h3 style={{ marginTop: 0 }}>Investment Summary</h3>
              <p>{investmentOutput.investment_summary}</p>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 12 }}>
                <p><strong>Property Price:</strong> {formatCurrency(investmentOutput.property_analysis.property_price)}</p>
                <p><strong>Rent Estimate:</strong> {formatCurrency(investmentOutput.property_analysis.rent_estimate)}/mo</p>
                <p><strong>Expenses:</strong> {formatCurrency(investmentOutput.property_analysis.expenses)}/mo</p>
                <p><strong>Monthly Mortgage:</strong> {formatCurrency(investmentOutput.analysis_results.monthly_mortgage_payment || 0)}/mo</p>
                <p><strong>Cap Rate:</strong> {investmentOutput.analysis_results.cap_rate}%</p>
                <p><strong>Cash Flow:</strong> {formatCurrency(investmentOutput.analysis_results.cash_flow)}/mo</p>
                <p><strong>Cash-on-Cash Return:</strong> {investmentOutput.analysis_results.cash_on_cash_return}%</p>
                <p><strong>ROI:</strong> {investmentOutput.analysis_results.roi}%</p>
              </div>
            </div>
            <div style={sectionStyle}>
              <h4>Recommendations</h4>
              <ul>{investmentOutput.recommendations.map((rec) => <li key={rec}>{rec}</li>)}</ul>
            </div>
          </div>
        )}
      </section>
    </main>
  );
}
