'use client';

import Link from 'next/link';

import styles from './page.module.css';

const SETTINGS_SECTIONS = [
  {
    title: 'Assistant Runtime',
    status: 'Active',
    body: 'Assistant mode, provider selection, learning state, and approval behavior are managed through the assistant workspace controls.',
    href: '/command-center',
    action: 'Open Assistant',
  },
  {
    title: 'Provider Status',
    status: 'Available',
    body: 'Model and provider health are visible in the assistant status controls so runtime failures do not look like normal chat responses.',
    href: '/command-center',
    action: 'Check Runtime',
  },
  {
    title: 'Workspace Preferences',
    status: 'Staged',
    body: 'User and app preferences that are not yet editable here should remain visible as staged areas instead of sending users to a missing page.',
    href: '/dashboard',
    action: 'Back to Today',
  },
];

export default function SettingsPage() {
  return (
    <main className={styles.page}>
      <section className={styles.header}>
        <div>
          <span className={styles.eyebrow}>Workspace</span>
          <h1>Settings</h1>
          <p>Runtime and preference entry points for the operator system.</p>
        </div>
        <Link href="/command-center" className={styles.primaryLink}>
          Assistant Settings
        </Link>
      </section>

      <section className={styles.grid} aria-label="Settings areas">
        {SETTINGS_SECTIONS.map((section) => (
          <article key={section.title} className={styles.panel}>
            <div className={styles.panelHeader}>
              <h2>{section.title}</h2>
              <span>{section.status}</span>
            </div>
            <p>{section.body}</p>
            <Link href={section.href} className={styles.secondaryLink}>
              {section.action}
            </Link>
          </article>
        ))}
      </section>
    </main>
  );
}
