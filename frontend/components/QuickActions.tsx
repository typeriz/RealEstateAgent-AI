'use client';

import Link from 'next/link';

export default function QuickActions() {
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
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    textAlign: 'center' as const,
    textDecoration: 'none',
    minHeight: 180,
    justifyContent: 'center',
  };

  const iconStyle: React.CSSProperties = {
    fontSize: 36,
    marginBottom: 12,
    transition: 'transform 0.2s ease',
  };

  const labelStyle: React.CSSProperties = {
    fontSize: 18,
    fontWeight: 600,
    marginBottom: 8,
    color: '#1e293b',
  };

  const descriptionStyle: React.CSSProperties = {
    color: '#64748b',
    fontSize: 14,
    lineHeight: 1.4,
    marginBottom: 0,
  };

  const actions = [
    {
      href: '/listings',
      icon: '🏠',
      label: 'Listings',
      description: 'Create and manage property listings',
      color: '#a855f7',
    },
    {
      href: '/leads',
      icon: '👤',
      label: 'Leads',
      description: 'Manage buyer and seller inquiries',
      color: '#14b8a6',
    },
    {
      href: '/pipeline',
      icon: '💰',
      label: 'Pipeline',
      description: 'Review deal flow and next actions',
      color: '#3b82f6',
    },
  ];

  return (
    <div style={sectionStyle}>
      <h2 style={titleStyle}>Quick Actions</h2>
      <div style={gridStyle}>
        {actions.map((action) => (
          <Link
            key={action.href}
            href={action.href}
            style={cardStyle}
            onMouseEnter={(e) => {
              e.currentTarget.style.transform = 'translateY(-4px)';
              e.currentTarget.style.boxShadow = '0 20px 40px rgba(15, 23, 42, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.5)';
              const icon = e.currentTarget.querySelector('div');
              if (icon) {
                (icon as HTMLElement).style.transform = 'scale(1.1)';
              }
            }}
            onMouseLeave={(e) => {
              e.currentTarget.style.transform = 'translateY(0)';
              e.currentTarget.style.boxShadow = '0 10px 30px rgba(15, 23, 42, 0.05), inset 0 1px 0 rgba(255, 255, 255, 0.5)';
              const icon = e.currentTarget.querySelector('div');
              if (icon) {
                (icon as HTMLElement).style.transform = 'scale(1)';
              }
            }}
          >
            <div style={iconStyle}>{action.icon}</div>
            <div style={labelStyle}>{action.label}</div>
            <div style={descriptionStyle}>{action.description}</div>
          </Link>
        ))}
      </div>
    </div>
  );
}
