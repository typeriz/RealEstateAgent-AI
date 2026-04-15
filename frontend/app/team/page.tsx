import Link from 'next/link';

import { isAgentMode, isSingleUserMode } from '@/lib/productMode';

export default function TeamPage() {
  if (isSingleUserMode()) {
    return (
      <main style={{ padding: '40px 32px', display: 'grid', gap: 20 }}>
        <div style={{ display: 'grid', gap: 10, maxWidth: 720 }}>
          <div style={{ fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.12em', opacity: 0.7 }}>
            Unavailable
          </div>
          <h1 style={{ margin: 0, fontSize: 'clamp(2rem, 4vw, 3rem)', lineHeight: 1.02, letterSpacing: '-0.04em' }}>
            Team workspace unavailable
          </h1>
          <p style={{ margin: 0, fontSize: '1rem', lineHeight: 1.6, opacity: 0.84 }}>
            This build is running in single-user mode, so brokerage controls, team management, approvals, and office-wide routing are turned off.
          </p>
        </div>

        <section style={{ display: 'grid', gap: 12, maxWidth: 760, padding: 20, borderRadius: 24, border: '1px solid var(--border-1)', background: 'var(--surface-1)' }}>
          <h2 style={{ margin: 0, fontSize: '1.1rem' }}>What to use instead</h2>
          <ul style={{ margin: 0, paddingLeft: 20, lineHeight: 1.7, opacity: 0.9 }}>
            <li>Use Today for daily priorities and urgent work</li>
            <li>Use Leads for CRM follow-up and contact management</li>
            <li>Use Lead Studio for drafting and workflow execution</li>
          </ul>
          <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
            <Link href="/dashboard">Go to Today</Link>
            <Link href="/leads">Open Leads</Link>
            <Link href="/leads/studio">Open Lead Studio</Link>
          </div>
        </section>
      </main>
    );
  }

  if (isAgentMode()) {
    return (
      <main style={{ padding: '40px 32px', display: 'grid', gap: 20 }}>
        <div style={{ display: 'grid', gap: 10, maxWidth: 720 }}>
          <div style={{ fontSize: 12, textTransform: 'uppercase', letterSpacing: '0.12em', opacity: 0.7 }}>
            Coming soon
          </div>
          <h1 style={{ margin: 0, fontSize: 'clamp(2rem, 4vw, 3rem)', lineHeight: 1.02, letterSpacing: '-0.04em' }}>
            Broker and team features are on the way
          </h1>
          <p style={{ margin: 0, fontSize: '1rem', lineHeight: 1.6, opacity: 0.84 }}>
            Right now the product is focused on agent mode: leads, inbox, drafting, tasks, and daily workflow.
            Team controls, approvals, ownership routing, and broker analytics will arrive in a later release.
          </p>
        </div>

        <section style={{ display: 'grid', gap: 12, maxWidth: 760, padding: 20, borderRadius: 24, border: '1px solid var(--border-1)', background: 'var(--surface-1)' }}>
          <h2 style={{ margin: 0, fontSize: '1.1rem' }}>Planned broker-mode capabilities</h2>
          <ul style={{ margin: 0, paddingLeft: 20, lineHeight: 1.7, opacity: 0.9 }}>
            <li>Multi-agent lead routing and ownership</li>
            <li>Approval workflows for outbound communication</li>
            <li>Shared team policies and automation rules</li>
            <li>Broker oversight and office analytics</li>
          </ul>
          <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
            <Link href="/dashboard">Go to Today</Link>
            <Link href="/leads">Open Leads</Link>
            <Link href="/leads/studio">Open Lead Studio</Link>
          </div>
        </section>
      </main>
    );
  }

  return (
    <main style={{ padding: '40px 32px' }}>
      <h1>Team</h1>
      <p>Broker mode will live here.</p>
    </main>
  );
}
