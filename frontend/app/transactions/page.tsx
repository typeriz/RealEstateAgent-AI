'use client';

import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';

import { fetchJson } from '@/lib/api';
import { formatDateTimeValue, getClientLocale } from '@/lib/locale';
import type { TCDashboardRow, TCQuickAction, TransactionsSummaryResponse } from '@/types/dashboard';

import styles from './page.module.css';

type FilterId = 'at_risk' | 'closing_soon' | 'missing_disclosures' | 'needs_review' | 'stale_activity';

type UpcomingObligationRow = {
  id: string;
  lead_id: number;
  lead_name: string;
  title: string;
  due_date?: string | null;
  status: string;
  has_task_coverage: boolean;
};

function formatDate(value?: string | null) {
  if (!value) return 'No date';
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return formatDateTimeValue(parsed, getClientLocale(), {
    dateStyle: 'medium',
    timeStyle: value.includes('T') ? 'short' : undefined,
  }) || value;
}

function filterRow(row: TCDashboardRow, filterId: FilterId | null) {
  if (!filterId) return true;
  if (filterId === 'at_risk') return row.health_status === 'red';
  if (filterId === 'closing_soon') return Boolean(row.next_deadline && row.deadline_status && ['due_soon', 'overdue'].includes(row.deadline_status));
  if (filterId === 'missing_disclosures') return ['unclear', 'not_found'].includes(row.coverage_status);
  if (filterId === 'needs_review') return row.health_status !== 'green';
  return row.stale_activity;
}

function normalizeUpcomingObligation(item: Record<string, unknown>, index: number): UpcomingObligationRow {
  return {
    id: String(item.id ?? `obligation-${index}`),
    lead_id: Number(item.lead_id ?? 0),
    lead_name: String(item.lead_name ?? 'Transaction'),
    title: String(item.title ?? 'Upcoming obligation'),
    due_date: typeof item.due_date === 'string' ? item.due_date : null,
    status: String(item.status ?? 'tracked'),
    has_task_coverage: Boolean(item.has_task_coverage),
  };
}

function actionNode(action: TCQuickAction) {
  if (action.kind === 'route' && action.route) {
    return (
      <Link key={action.id} href={action.route} className={styles.actionLink}>
        {action.label}
      </Link>
    );
  }
  return (
    <button
      key={action.id}
      type="button"
      className={styles.actionButton}
      onClick={() => {
        if (!action.prompt) return;
        window.dispatchEvent(
          new CustomEvent('assistant:set-context', {
            detail: {
              open: true,
              prompt: action.prompt,
              context: { route: '/transactions' },
            },
          }),
        );
      }}
    >
      {action.label}
    </button>
  );
}

export default function TransactionsPage() {
  const [summary, setSummary] = useState<TransactionsSummaryResponse | null>(null);
  const [activeFilter, setActiveFilter] = useState<FilterId | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchJson<TransactionsSummaryResponse>('/transactions/summary')
      .then((response) => {
        setSummary(response);
        setError(null);
      })
      .catch((loadError) => setError(loadError instanceof Error ? loadError.message : 'Unable to load transactions.'));
  }, []);

  const filteredRows = useMemo(
    () => (summary?.rows ?? []).filter((row) => filterRow(row, activeFilter)),
    [activeFilter, summary?.rows],
  );
  const upcomingObligations = useMemo(
    () => (summary?.upcoming_obligations ?? []).map((item, index) => normalizeUpcomingObligation(item, index)).slice(0, 8),
    [summary?.upcoming_obligations],
  );

  if (error) {
    return <main className={styles.state}>Transactions unavailable: {error}</main>;
  }

  if (!summary) {
    return <main className={styles.state}>Loading transactions...</main>;
  }

  const metricCards = [
    { label: 'Active deals', value: summary.summary.active_deals, detail: 'Signals that currently meet TC activation rules.' },
    { label: 'At-risk deals', value: summary.summary.at_risk_deals, detail: 'Red health status or uncovered near-term deadline pressure.' },
    { label: 'Missing-doc alerts', value: summary.summary.missing_doc_alerts, detail: 'Coverage gaps that appear missing or unclear.' },
    { label: 'Overdue coordination tasks', value: summary.summary.overdue_coordination_tasks, detail: 'Internal follow-up work that has already slipped.' },
    { label: 'Deadlines due this week', value: summary.summary.deadlines_due_this_week, detail: 'Tracked obligations arriving in the next seven days.' },
  ];

  return (
    <main className={styles.page}>
      <section className={styles.hero}>
        <div className={styles.heroCopy}>
          <div className={styles.eyebrow}>Portfolio monitor</div>
          <h1 className={styles.title}>Transactions</h1>
          <p className={styles.subtitle}>Monitor active deals, document coverage gaps, and coordination deadlines from one focused transaction board.</p>
        </div>
        <div className={styles.heroMeta}>
          <span>Generated {formatDate(summary.generated_at)}</span>
          <Link href="/dashboard" className={styles.secondaryLink}>Open Today</Link>
        </div>
      </section>

      <section className={styles.metricGrid}>
        {metricCards.map((card) => (
          <article key={card.label} className={styles.metricCard}>
            <span>{card.label}</span>
            <strong>{card.value}</strong>
            <small>{card.detail}</small>
          </article>
        ))}
      </section>

      <section className={styles.filterBar} aria-label="Transaction filters">
        {summary.filters.map((filter) => {
          const isActive = activeFilter === filter.id;
          return (
            <button
              key={filter.id}
              type="button"
              className={isActive ? styles.filterButtonActive : styles.filterButton}
              aria-label={filter.label}
              aria-pressed={isActive}
              onClick={() => setActiveFilter(isActive ? null : (filter.id as FilterId))}
            >
              {filter.label}
              <span aria-hidden="true">{filter.count}</span>
            </button>
          );
        })}
      </section>

      <section className={styles.layout}>
        <section className={styles.primaryColumn}>
          <div className={styles.surface}>
            <div className={styles.sectionHeader}>
              <div>
                <div className={styles.sectionEyebrow}>Deal health</div>
                <h2>Portfolio view</h2>
              </div>
              <span>{filteredRows.length} visible</span>
            </div>
            <div className={styles.rowList}>
              {filteredRows.length ? (
                filteredRows.map((row) => (
                  <article key={row.lead_id} className={styles.rowCard}>
                    <div className={styles.rowTop}>
                      <div>
                        <strong>{row.lead_name}</strong>
                        <div className={styles.metaLine}>{row.stage.replace(/_/g, ' ')}</div>
                      </div>
                      <span className={`${styles.statusPill} ${styles[`status_${row.health_status}`]}`}>{row.health_label}</span>
                    </div>
                    <p className={styles.rowRisk}>{row.top_risk || 'No top risk recorded.'}</p>
                    <div className={styles.rowMetaGrid}>
                      <div>
                        <span>Missing items</span>
                        <strong>{row.missing_item_count}</strong>
                      </div>
                      <div>
                        <span>Next deadline</span>
                        <strong>{row.next_deadline ? formatDate(row.next_deadline) : 'No date found'}</strong>
                      </div>
                      <div>
                        <span>Coverage</span>
                        <strong>{row.coverage_status.replace(/_/g, ' ')}</strong>
                      </div>
                    </div>
                    <div className={styles.actionRow}>
                      {row.quick_actions.map((action) => actionNode(action))}
                    </div>
                  </article>
                ))
              ) : (
                <div className={styles.emptyState}>No active deals match the current filter.</div>
              )}
            </div>
          </div>
        </section>

        <aside className={styles.secondaryColumn}>
          <div className={styles.surface}>
            <div className={styles.sectionHeader}>
              <div>
                <div className={styles.sectionEyebrow}>Coverage gaps</div>
                <h2>Missing documents</h2>
              </div>
              <span>{summary.missing_coverage_groups.length}</span>
            </div>
            <div className={styles.cardList}>
              {summary.missing_coverage_groups.length ? (
                summary.missing_coverage_groups.map((group) => (
                  <article key={group.concept} className={styles.infoCard}>
                    <strong>{group.label}</strong>
                    <p>{group.count} active deal{group.count === 1 ? '' : 's'} need this coverage reviewed.</p>
                    <small>{group.lead_names.join(', ')}</small>
                  </article>
                ))
              ) : (
                <div className={styles.emptyState}>No portfolio-wide coverage gaps are active.</div>
              )}
            </div>
          </div>

          <div className={styles.surface}>
            <div className={styles.sectionHeader}>
              <div>
                <div className={styles.sectionEyebrow}>Due soon</div>
                <h2>Upcoming obligations</h2>
              </div>
              <span>{upcomingObligations.length}</span>
            </div>
            <div className={styles.cardList}>
              {upcomingObligations.length ? (
                upcomingObligations.map((item) => (
                  <article key={item.id} className={styles.infoCard}>
                    <strong>{item.title}</strong>
                    <p>Deal: {item.lead_name}</p>
                    <small>{item.due_date ? formatDate(item.due_date) : 'No date found'} • {item.has_task_coverage ? 'Task coverage found' : 'No task coverage found'}</small>
                  </article>
                ))
              ) : (
                <div className={styles.emptyState}>No upcoming obligations were returned.</div>
              )}
            </div>
          </div>

          <div className={styles.surface}>
            <div className={styles.sectionHeader}>
              <div>
                <div className={styles.sectionEyebrow}>Recent updates</div>
                <h2>Latest movement</h2>
              </div>
              <span>{summary.recent_updates.length}</span>
            </div>
            <div className={styles.cardList}>
              {summary.recent_updates.length ? (
                summary.recent_updates.map((update) => (
                  <article key={update.id} className={styles.infoCard}>
                    <strong>{update.title}</strong>
                    <p>{update.description}</p>
                    <small>Lead: {update.lead_name} • {formatDate(update.timestamp)}</small>
                  </article>
                ))
              ) : (
                <div className={styles.emptyState}>No recent document or timeline updates were returned.</div>
              )}
            </div>
          </div>
        </aside>
      </section>
    </main>
  );
}
