'use client';

import { HistoryEntry } from '@/types/dashboard';

interface RecentActivityProps {
  entries: HistoryEntry[];
}

export default function RecentActivity({ entries }: RecentActivityProps) {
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

  const containerStyle: React.CSSProperties = {
    background: 'rgba(255, 255, 255, 0.85)',
    backdropFilter: 'blur(12px) saturate(180%)',
    WebkitBackdropFilter: 'blur(12px) saturate(180%)',
    borderRadius: 16,
    border: '1px solid rgba(255, 255, 255, 0.6)',
    boxShadow: '0 10px 30px rgba(15, 23, 42, 0.05), inset 0 1px 0 rgba(255, 255, 255, 0.5)',
    overflow: 'hidden',
  };

  const dividerStyle: React.CSSProperties = {
    borderTop: '1px solid rgba(100, 116, 139, 0.15)',
  };

  const entryRowStyle: React.CSSProperties = {
    display: 'flex',
    alignItems: 'flex-start',
    gap: 16,
    padding: '20px 24px',
    transition: 'background-color 0.15s ease',
  };

  const badgeStyle = (kind: string): React.CSSProperties => {
    const colors = {
      listing: '#a855f7',
      lead: '#14b8a6',
      investment: '#3b82f6',
    };
    return {
      width: 12,
      height: 12,
      borderRadius: '50%',
      backgroundColor: colors[kind as keyof typeof colors] || '#64748b',
      flexShrink: 0,
      marginTop: 2,
    };
  };

  const labelStyle: React.CSSProperties = {
    fontWeight: 600,
    fontSize: 15,
    color: '#1e293b',
    textTransform: 'capitalize' as const,
    marginBottom: 4,
  };

  const timeStyle: React.CSSProperties = {
    color: '#94a3b8',
    fontSize: 13,
    marginLeft: 8,
    flexShrink: 0,
  };

  const descriptionStyle: React.CSSProperties = {
    color: '#64748b',
    fontSize: 14,
    lineHeight: 1.5,
    marginTop: 4,
  };

  if (entries.length === 0) {
    return (
      <div style={sectionStyle}>
        <h2 style={titleStyle}>Recent Activity</h2>
        <div style={containerStyle}>
          <p style={{ padding: 24, color: '#94a3b8', textAlign: 'center' }}>No recent activity</p>
        </div>
      </div>
    );
  }

  return (
    <div style={sectionStyle}>
      <h2 style={titleStyle}>Recent Activity</h2>
      <div style={containerStyle}>
        {entries.map((entry, index) => (
          <div key={index}>
            <div style={entryRowStyle}>
              <div style={badgeStyle(entry.kind)}></div>
              <div style={{ flex: 1 }}>
                <div style={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap' }}>
                  <span style={labelStyle}>{entry.kind}</span>
                  <span style={timeStyle}>
                    {new Date(entry.created_at).toLocaleString()}
                  </span>
                </div>
                <div style={descriptionStyle}>
                  {entry.kind === 'listing' && (
                    <p>Created listing for {String(entry.input.address ?? 'property')}</p>
                  )}
                  {entry.kind === 'lead' && (
                    <p>Replied to lead: {String(entry.input.lead_name ?? 'contact')}</p>
                  )}
                  {entry.kind === 'investment' && (
                    <p>
                      Calculated investment for{' '}
                      {entry.input.property_price
                        ? `$${Number(entry.input.property_price).toLocaleString()}`
                        : 'property'}
                    </p>
                  )}
                </div>
              </div>
            </div>
            {index < entries.length - 1 && <div style={dividerStyle}></div>}
          </div>
        ))}
      </div>
    </div>
  );
}
