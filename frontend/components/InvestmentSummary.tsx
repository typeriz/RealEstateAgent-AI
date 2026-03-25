'use client';

type InvestmentSummaryType = {
  avg_cap_rate: number;
  avg_cash_flow: number;
  total_investments: number;
};

interface InvestmentSummaryProps {
  summary: InvestmentSummaryType;
}

export default function InvestmentSummary({ summary }: InvestmentSummaryProps) {
  const sectionStyle: React.CSSProperties = {
    marginBottom: 32,
  };

  const titleStyle: React.CSSProperties = {
    fontSize: 24,
    fontWeight: 700,
    marginBottom: 16,
    color: '#1e293b',
    textAlign: 'center',
  };

  const containerStyle: React.CSSProperties = {
    background: 'rgba(255, 255, 255, 0.85)',
    backdropFilter: 'blur(12px) saturate(180%)',
    WebkitBackdropFilter: 'blur(12px) saturate(180%)',
    borderRadius: 16,
    border: '1px solid rgba(255, 255, 255, 0.6)',
    padding: 24,
    boxShadow: '0 10px 30px rgba(15, 23, 42, 0.05), inset 0 1px 0 rgba(255, 255, 255, 0.5)',
    overflow: 'hidden',
  };

  const gridStyle: React.CSSProperties = {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
    gap: 24,
  };

  const cardStyle: React.CSSProperties = {
    background: 'rgba(255, 255, 255, 0.7)',
    backdropFilter: 'blur(12px) saturate(180%)',
    WebkitBackdropFilter: 'blur(12px) saturate(180%)',
    borderRadius: 16,
    border: '1px solid rgba(255, 255, 255, 0.6)',
    padding: 24,
    boxShadow: '0 10px 30px rgba(15, 23, 42, 0.05), inset 0 1px 0 rgba(255, 255, 255, 0.5)',
    transition: 'transform 0.2s ease, box-shadow 0.2s ease',
    textAlign: 'center' as const,
  };

  const labelStyle: React.CSSProperties = {
    color: '#64748b',
    fontSize: 14,
    marginBottom: 8,
    fontWeight: 500,
  };

  const valueStyle: React.CSSProperties = {
    fontSize: 28,
    fontWeight: 700,
    marginBottom: 4,
  };

  const descriptionStyle: React.CSSProperties = {
    color: '#64748b',
    fontSize: 13,
    lineHeight: 1.4,
  };

  return (
    <div style={sectionStyle}>
      <h2 style={titleStyle}>Investment Summary</h2>
      <div style={containerStyle}>
        <div style={gridStyle}>
          <div style={cardStyle}>
            <div style={labelStyle}>Avg. Cap Rate</div>
            <div style={valueStyle}>{summary.avg_cap_rate.toFixed(2)}%</div>
            <div style={descriptionStyle}>Return on investment</div>
          </div>

          <div style={cardStyle}>
            <div style={labelStyle}>Avg. Cash Flow</div>
            <div style={valueStyle}>${summary.avg_cash_flow.toLocaleString()}</div>
            <div style={descriptionStyle}>Monthly cash flow</div>
          </div>

          <div style={cardStyle}>
            <div style={labelStyle}>Total Investments</div>
            <div style={valueStyle}>{summary.total_investments}</div>
            <div style={descriptionStyle}>Properties analyzed</div>
          </div>
        </div>
      </div>
    </div>
  );
}
