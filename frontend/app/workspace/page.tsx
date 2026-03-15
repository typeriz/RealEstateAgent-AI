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

// Glass theme styles
const glassBackgroundStyle: React.CSSProperties = {
  background: 'linear-gradient(135deg, #f5f7fb, #eef2ff, #f8fafc)',
  fontFamily: '-apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", Roboto, sans-serif',
  padding: 32,
  maxWidth: 1100,
  margin: '0 auto',
  minHeight: '100vh',
};

const glassCardStyle: React.CSSProperties = {
  marginTop: 32,
  padding: 24,
  backgroundColor: 'rgba(255, 255, 255, 0.75)',
  borderRadius: 18,
  border: '1px solid rgba(255, 255, 255, 0.3)',
  backdropFilter: 'blur(12px) saturate(180%)',
  boxShadow: '0 10px 30px rgba(15, 23, 42, 0.05), inset 0 1px 0 rgba(255, 255, 255, 0.5)',
  WebkitBackdropFilter: 'blur(12px) saturate(180%)',
};

const sectionStyle: React.CSSProperties = {
  ...glassCardStyle,
  marginTop: 32,
  padding: 24,
};

const glassInputStyle: React.CSSProperties = {
  display: 'block',
  width: '100%',
  marginTop: 6,
  padding: '10px 12px',
  borderRadius: 12,
  border: '1px solid rgba(255, 255, 255, 0.3)',
  fontSize: 14,
  fontFamily: '-apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", Roboto, sans-serif',
  boxSizing: 'border-box',
  backgroundColor: 'rgba(255, 255, 255, 0.8)',
  backdropFilter: 'blur(4px) saturate(120%)',
  WebkitBackdropFilter: 'blur(4px) saturate(120%)',
  color: '#1e293b',
};

const primaryButtonStyle: React.CSSProperties = {
  marginTop: 20,
  padding: '12px 24px',
  background: 'linear-gradient(135deg, #3b82f6, #1d4ed8)',
  color: 'white',
  border: 'none',
  borderRadius: 12,
  cursor: 'pointer',
  fontWeight: 600,
  boxShadow: '0 4px 6px rgba(0, 0, 0, 0.1), 0 1px 3px rgba(0, 0, 0, 0.08)',
  transition: 'all 0.2s ease',
};

const secondaryButtonStyle: React.CSSProperties = {
  padding: '8px 12px',
  backgroundColor: 'rgba(255, 255, 255, 0.7)',
  color: '#1d4ed8',
  border: '1px solid rgba(255, 255, 255, 0.3)',
  borderRadius: 12,
  cursor: 'pointer',
  fontWeight: 600,
  marginRight: 8,
  marginTop: 8,
  backdropFilter: 'blur(4px) saturate(120%)',
  WebkitBackdropFilter: 'blur(4px) saturate(120%)',
  transition: 'all 0.2s ease',
};

const headingStyle: React.CSSProperties = {
  fontWeight: 600,
  letterSpacing: -0.5,
  lineHeight: 1.2,
};

const sectionHeadingStyle: React.CSSProperties = {
  ...headingStyle,
  fontSize: 24,
  marginBottom: 8,
};

const subheadingStyle: React.CSSProperties = {
  ...headingStyle,
  fontSize: 18,
  marginBottom: 12,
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
    roi: number,
    monthly_mortgage_payment?: number,
    net_operating_income?: number,
  };
  investment_summary: string;
  recommendations: string[];
};

type HistoryEntry = {
  kind: 'listing' | 'lead' | 'investment' | string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  created_at: string;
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

function formatTimestamp(value: string): string {
  return new Date(value).toLocaleString();
}

function getHistoryPreview(entry: HistoryEntry): string {
  if (entry.kind === 'listing') {
    return String(entry.output.mls_description || entry.output.headline || 'Listing generated');
  }
  if (entry.kind === 'lead') {
    return String(entry.output.reply || 'Lead reply generated');
  }
  if (entry.kind === 'investment') {
    return String(entry.output.investment_summary || 'Investment analysis generated');
  }
  return 'Generation saved';
}

function getHistoryTypeColor(kind: string): string {
  switch (kind) {
    case 'listing': return '#3b82f6'; // blue
    case 'lead': return '#10b981'; // green
    case 'investment': return '#8b5cf6'; // purple
    default: return '#64748b'; // gray
  }
}

export default function WorkspacePage() {
  const apiBaseUrl = useMemo(() => getApiBaseUrl(), []);
  const [health, setHealth] = useState<HealthResponse>({ status: 'loading' });
  const [listingOutput, setListingOutput] = useState<ListingOutput | null>(null);
  const [leadOutput, setLeadOutput] = useState<LeadOutput | null>(null);
  const [investmentOutput, setInvestmentOutput] = useState<InvestmentOutput | null>(null);
  const [recentHistory, setRecentHistory] = useState<HistoryEntry[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [copyMessage, setCopyMessage] = useState<string | null>(null);
  const [listingLoading, setListingLoading] = useState(false);
  const [leadLoading, setLeadLoading] = useState(false);
  const [investmentLoading, setInvestmentLoading] = useState(false);
  const [listingError, setListingError] = useState<string | null>(null);
  const [leadError, setLeadError] = useState<string | null>(null);
  const [investmentError, setInvestmentError] = useState<string | null>(null);
  const [historyFilter, setHistoryFilter] = useState<'all' | 'listing' | 'lead' | 'investment'>('all');

  const loadRecentHistory = async (filter: 'all' | 'listing' | 'lead' | 'investment' = 'all') => {
    setHistoryLoading(true);
    setHistoryError(null);
    try {
      let url = `${apiBaseUrl}/history/recent?limit=20`;
      if (filter !== 'all') {
        const historyPathByFilter = {
          listing: 'listings',
          lead: 'leads',
          investment: 'investments',
        } as const;
        url = `${apiBaseUrl}/history/${historyPathByFilter[filter]}?limit=20`;
      }
      const response = await fetch(url, { cache: 'no-store' });
      if (!response.ok) {
        throw new Error(await response.text());
      }
      const result: HistoryEntry[] = await response.json();
      setRecentHistory(result);
    } catch (error) {
      setHistoryError(error instanceof Error ? error.message : 'Failed to load recent history');
    } finally {
      setHistoryLoading(false);
    }
  };

  useEffect(() => {
    getHealth()
      .then(setHealth)
      .catch(() => setHealth({ status: 'offline' }));

    loadRecentHistory();
  }, []);

  useEffect(() => {
    if (!copyMessage) return;
    const timer = setTimeout(() => setCopyMessage(null), 2200);
    return () => clearTimeout(timer);
  }, [copyMessage]);

  const copyText = async (label: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopyMessage(`${label} copied.`);
    } catch {
      setCopyMessage(`Could not copy ${label.toLowerCase()}.`);
    }
  };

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
        throw new Error(`HTTP error! status: ${response.status} - ${await response.text()}`);
      }

      const result: ListingOutput = await response.json();
      setListingOutput(result);
      loadRecentHistory(historyFilter);
    } catch (error) {
      setListingError(error instanceof Error ? error.message : 'Failed to generate listing. Please check your inputs and try again.');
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
        throw new Error(`HTTP error! status: ${response.status} - ${await response.text()}`);
      }

      const result: LeadOutput = await response.json();
      setLeadOutput(result);
      loadRecentHistory(historyFilter);
    } catch (error) {
      setLeadError(error instanceof Error ? error.message : 'Failed to generate lead reply. Please check your inputs and try again.');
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
        throw new Error(`HTTP error! status: ${response.status} - ${await response.text()}`);
      }

      const result: InvestmentOutput = await response.json();
      setInvestmentOutput(result);
      loadRecentHistory(historyFilter);
    } catch (error) {
      setInvestmentError(error instanceof Error ? error.message : 'Failed to analyze investment. Please check your inputs and try again.');
    } finally {
      setInvestmentLoading(false);
    }
  };

  const handleFilterChange = (filter: 'all' | 'listing' | 'lead' | 'investment') => {
    setHistoryFilter(filter);
    loadRecentHistory(filter);
  };

  return (
    <main style={glassBackgroundStyle}>
      <style>{`
        @keyframes spin {
          0% { transform: rotate(0deg); }
          100% { transform: rotate(360deg); }
        }
        input:focus, textarea:focus {
          outline: 2px solid #3b82f6;
          outline-offset: 2px;
        }
      `}</style>
      <h1 style={{ marginBottom: 8, ...headingStyle }}>Agent workspace</h1>
      <p style={{ color: '#475569' }}>
        Current backend status: <strong style={health.status === 'healthy' ? { color: '#10b981' } : { color: '#ef4444' }}>{health.status}</strong>
      </p>
      {copyMessage ? <p style={{ color: '#166534', fontWeight: 600 }}>{copyMessage}</p> : null}

      <section style={sectionStyle}>
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'center' }}>
          <div>
            <h2 style={{ marginBottom: 8 }}>Recent History</h2>
            <p style={{ marginTop: 0, color: '#475569' }}>Latest saved generations across listings, leads, and investments.</p>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button onClick={() => {
              loadRecentHistory(historyFilter);
              setCopyMessage('History refreshed successfully!');
              setTimeout(() => setCopyMessage(null), 2200);
            }} style={{ ...secondaryButtonStyle, marginTop: 0 }}>Refresh history</button>
            <div style={{ display: 'flex', gap: 4, marginLeft: 8 }}>
              <button
                onClick={() => handleFilterChange('all')}
                style={{
                  ...secondaryButtonStyle,
                  marginTop: 0,
                  backgroundColor: historyFilter === 'all' ? '#2563eb' : '#eff6ff',
                  color: historyFilter === 'all' ? 'white' : '#1d4ed8'
                }}
              >
                All
              </button>
              <button
                onClick={() => handleFilterChange('listing')}
                style={{
                  ...secondaryButtonStyle,
                  marginTop: 0,
                  backgroundColor: historyFilter === 'listing' ? '#3b82f6' : '#eff6ff',
                  color: historyFilter === 'listing' ? 'white' : '#1d4ed8'
                }}
              >
                Listings
              </button>
              <button
                onClick={() => handleFilterChange('lead')}
                style={{
                  ...secondaryButtonStyle,
                  marginTop: 0,
                  backgroundColor: historyFilter === 'lead' ? '#10b981' : '#eff6ff',
                  color: historyFilter === 'lead' ? 'white' : '#1d4ed8'
                }}
              >
                Leads
              </button>
              <button
                onClick={() => handleFilterChange('investment')}
                style={{
                  ...secondaryButtonStyle,
                  marginTop: 0,
                  backgroundColor: historyFilter === 'investment' ? '#8b5cf6' : '#eff6ff',
                  color: historyFilter === 'investment' ? 'white' : '#1d4ed8'
                }}
              >
                Investments
              </button>
            </div>
          </div>
        </div>
        {historyError ? (
          <div style={{
            padding: 16,
            backgroundColor: '#fee2e2',
            color: '#b91c1c',
            borderRadius: 8,
            marginTop: 16,
            border: '1px solid #fecaca'
          }}>
            <strong>Error loading history:</strong> {historyError}
          </div>
        ) : null}
        {historyLoading ? (
          <div style={{ padding: 16, textAlign: 'center', color: '#475569' }}>
            Loading recent history...
          </div>
        ) : null}
        {!historyLoading && recentHistory.length === 0 ? (
          <div style={{ padding: 16, textAlign: 'center', color: '#475569', fontStyle: 'italic' }}>
            No saved generations yet. Try generating a listing, lead reply, or investment analysis to see results here.
          </div>
        ) : null}
        <div style={{ display: 'grid', gap: 12, marginTop: 16 }}>
          {recentHistory.map((entry) => (
            <div
              key={`${entry.kind}-${entry.created_at}`}
              style={{
                border: `1px solid #e2e8f0`,
                borderRadius: 12,
                padding: 16,
                position: 'relative'
              }}
            >
              <div style={{
                display: 'flex',
                justifyContent: 'space-between',
                gap: 12,
                alignItems: 'center',
                marginBottom: 8
              }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <span
                    style={{
                      width: 12,
                      height: 12,
                      borderRadius: '50%',
                      backgroundColor: getHistoryTypeColor(entry.kind),
                      display: 'inline-block'
                    }}
                  ></span>
                  <strong style={{ textTransform: 'capitalize' }}>{entry.kind}</strong>
                </div>
                <span style={{ color: '#64748b', fontSize: 13 }}>{formatTimestamp(entry.created_at)}</span>
              </div>
              <p style={{ margin: 0, color: '#334155' }}>{getHistoryPreview(entry)}</p>
            </div>
          ))}
        </div>
      </section>

      <section style={sectionStyle}>
        <h2>MLS Listing Generator</h2>
        <p>Required inputs for California-safe MLS drafting:</p>
        <ul>
          {requiredFields.map((field) => <li key={field}>{field}</li>)}
        </ul>

        <form onSubmit={handleGenerateListing} style={{ marginTop: 20 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 16 }}>
            <label>Address<input name="address" style={glassInputStyle} placeholder="123 Main St, Los Angeles, CA" required /></label>
            <label>Price<input name="price" type="number" style={glassInputStyle} placeholder="1250000" required /></label>
            <label>Property Type<input name="propertyType" style={glassInputStyle} defaultValue="Single-family home" /></label>
            <label>City<input name="city" style={glassInputStyle} placeholder="Los Angeles" required /></label>
            <label>Beds<input name="beds" type="number" style={glassInputStyle} placeholder="3" required /></label>
            <label>Baths<input name="baths" type="number" step="0.5" style={glassInputStyle} placeholder="2.5" required /></label>
            <label>Square footage<input name="sqft" type="number" style={glassInputStyle} placeholder="1850" required /></label>
            <label>Neighborhood<input name="neighborhood" style={glassInputStyle} placeholder="Westwood" required /></label>
            <label>Tone<select name="tone" style={glassInputStyle}>
              <option value="modern, confident, warm">Modern & Warm</option>
              <option value="luxury, sophisticated, elegant">Luxury & Sophisticated</option>
              <option value="casual, friendly, approachable">Casual & Friendly</option>
            </select></label>
          </div>

          <div style={{ marginTop: 16, display: 'grid', gap: 16 }}>
            <label>Neighborhood highlights<textarea name="neighborhoodHighlights" style={{ ...glassInputStyle, minHeight: 96 }} placeholder="Walkability&#10;Dining&#10;Parks" required /></label>
            <label>Upgrades<textarea name="upgrades" style={{ ...glassInputStyle, minHeight: 96 }} placeholder="New kitchen&#10;Updated roof&#10;EV charger" required /></label>
            <label>HOA information<textarea name="hoaInfo" style={{ ...glassInputStyle, minHeight: 96 }} placeholder="HOA dues, amenities, rules, transfer fees" required /></label>
            <label>Features<textarea name="features" style={{ ...glassInputStyle, minHeight: 96 }} placeholder="Pool&#10;Garage&#10;Fireplace" /></label>
          </div>

          <button type="submit" disabled={listingLoading} style={{ ...primaryButtonStyle, opacity: listingLoading ? 0.7 : 1 }}>
            {listingLoading ? (
              <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <span className="loading-spinner" style={{ width: '16px', height: '16px', border: '2px solid #ffffff', borderTop: '2px solid transparent', borderRadius: '50%', animation: 'spin 1s linear infinite' }}></span>
                Generating...
              </span>
            ) : 'Generate MLS Listing'}
          </button>
          {listingError ? <p style={{ color: '#b91c1c', marginTop: 12 }}>{listingError}</p> : null}
        </form>

        {listingOutput && (
          <div style={{ marginTop: 32, display: 'grid', gap: 16 }}>
            <div style={{
              ...sectionStyle,
              border: '2px solid #10b981',
              backgroundColor: '#f0fdf4'
            }}>
              <h3 style={{ marginTop: 0, color: '#10b981' }}>✅ MLS Listing Generated Successfully!</h3>
              <h4>MLS Description</h4>
              <p>{listingOutput.mls_description}</p>
              <button onClick={() => copyText('MLS description', listingOutput.mls_description)} style={secondaryButtonStyle}>Copy MLS description</button>
              <h4>Social Media Version</h4>
              <p>{listingOutput.social_version}</p>
              <button onClick={() => copyText('Social version', listingOutput.social_version)} style={secondaryButtonStyle}>Copy social version</button>
              {listingOutput.luxury_version ? (
                <>
                  <h4>Luxury Version</h4>
                  <p>{listingOutput.luxury_version}</p>
                  <button onClick={() => copyText('Luxury version', listingOutput.luxury_version || '')} style={secondaryButtonStyle}>Copy luxury version</button>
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
            <label>Lead Name<input name="leadName" style={glassInputStyle} placeholder="Jordan Lee" required /></label>
            <label>Property Address<input name="propertyAddress" style={glassInputStyle} placeholder="123 Main St, Los Angeles, CA" required /></label>
            <label style={{ gridColumn: '1 / -1' }}>Agent Name<input name="agentName" style={glassInputStyle} placeholder="Riz" defaultValue="Riz" required /></label>
          </div>
          <div style={{ marginTop: 16 }}>
            <label>Lead Message<textarea name="leadMessage" style={{ ...glassInputStyle, minHeight: 120 }} placeholder="I'm interested in this property and would like to schedule a showing." required /></label>
          </div>
          <button type="submit" disabled={leadLoading} style={{ ...primaryButtonStyle, opacity: leadLoading ? 0.7 : 1 }}>
            {leadLoading ? (
              <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <span className="loading-spinner" style={{ width: '16px', height: '16px', border: '2px solid #ffffff', borderTop: '2px solid transparent', borderRadius: '50%', animation: 'spin 1s linear infinite' }}></span>
                Generating...
              </span>
            ) : 'Generate Lead Reply'}
          </button>
          {leadError ? <p style={{ color: '#b91c1c', marginTop: 12 }}>{leadError}</p> : null}
        </form>
        {leadOutput && (
          <div style={{ marginTop: 24, ...sectionStyle, border: '2px solid #3b82f6', backgroundColor: '#eff6ff' }}>
            <h3 style={{ marginTop: 0, color: '#3b82f6' }}>✅ Lead Reply Generated Successfully!</h3>
            <p>{leadOutput.reply}</p>
            <button onClick={() => copyText('Lead reply', leadOutput.reply)} style={secondaryButtonStyle}>Copy lead reply</button>
          </div>
        )}
      </section>

      <section style={sectionStyle}>
        <h2>Investment Analyzer</h2>
        <p>Calculate cap rate, cash flow, cash-on-cash return, and ROI from a deal scenario.</p>
        <form onSubmit={handleGenerateInvestmentAnalysis} style={{ marginTop: 20 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 16 }}>
            <label>Property Price<input name="investmentPrice" type="number" style={glassInputStyle} placeholder="500000" required /></label>
            <label>Rent Estimate (monthly)<input name="rentEstimate" type="number" style={glassInputStyle} placeholder="3000" required /></label>
            <label>Expenses (monthly)<input name="expenses" type="number" style={glassInputStyle} placeholder="1200" required /></label>
            <label>Down Payment<input name="downPayment" type="number" style={glassInputStyle} placeholder="100000" required /></label>
            <label>Loan Term (years)<input name="loanTerm" type="number" style={glassInputStyle} defaultValue="30" required /></label>
            <label>Interest Rate (%)<input name="interestRate" type="number" step="0.1" style={glassInputStyle} defaultValue="6.5" required /></label>
          </div>
          <button type="submit" disabled={investmentLoading} style={{ ...primaryButtonStyle, opacity: investmentLoading ? 0.7 : 1 }}>
            {investmentLoading ? (
              <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <span className="loading-spinner" style={{ width: '16px', height: '16px', border: '2px solid #ffffff', borderTop: '2px solid transparent', borderRadius: '50%', animation: 'spin 1s linear infinite' }}></span>
                Analyzing...
              </span>
            ) : 'Analyze Investment'}
          </button>
          {investmentError ? <p style={{ color: '#b91c1c', marginTop: 12 }}>{investmentError}</p> : null}
        </form>
        {investmentOutput && (
          <div style={{ marginTop: 24, display: 'grid', gap: 16 }}>
            <div style={{
              ...sectionStyle,
              border: '2px solid #8b5cf6',
              backgroundColor: '#f5f3ff'
            }}>
              <h3 style={{ marginTop: 0, color: '#8b5cf6' }}>✅ Investment Analysis Complete!</h3>
              <p>{investmentOutput.investment_summary}</p>
              <button onClick={() => copyText('Investment summary', investmentOutput.investment_summary)} style={secondaryButtonStyle}>Copy investment summary</button>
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
