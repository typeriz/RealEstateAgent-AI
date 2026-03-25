'use client';

import { DashboardStats as DashboardStatsType } from '@/types/dashboard';

interface DashboardStatsProps {
  stats: DashboardStatsType;
}

export default function DashboardStats({ stats }: DashboardStatsProps) {
  const sectionStyle: React.CSSProperties = {
    marginBottom: 32,
  };

  const titleStyle: React.CSSProperties = {
    fontSize: 28,
    fontWeight: 700,
    marginBottom: 24,
    color: '#1e293b',
    textAlign: 'center',
  };

  const gridStyle: React.CSSProperties = {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
    gap: 24,
  };

  const cardStyle: React.CSSProperties = {
    background: 'rgba(255, 255, 255, 0.85)',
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
    fontSize: 32,
    fontWeight: 700,
    marginBottom: 4,
  };

  return (
    <div style={sectionStyle}>
      <h2 style={titleStyle}>Dashboard Overview</h2>
      <div style={gridStyle}>
        <div style={cardStyle}>
          <div style={labelStyle}>Total Listings</div>
          <div style={{ ...valueStyle, color: '#9333ea' }}>{stats.total_listings}</div>
        </div>

        <div style={cardStyle}>
          <div style={labelStyle}>Total Leads</div>
          <div style={{ ...valueStyle, color: '#14b8a6' }}>{stats.total_leads}</div>
        </div>

        <div style={cardStyle}>
          <div style={labelStyle}>Total Investments</div>
          <div style={{ ...valueStyle, color: '#3b82f6' }}>{stats.total_investments}</div>
        </div>
      </div>
    </div>
  );
}
