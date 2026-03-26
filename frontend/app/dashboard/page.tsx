'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';

import PropertyCard from '@/components/ui/PropertyCard';
import RecommendationCard from '@/components/ui/RecommendationCard';
import ScoreBadge from '@/components/ui/ScoreBadge';
import TimelineItem from '@/components/ui/TimelineItem';
import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { fetchJson, sendJson, updateJson } from '@/lib/api';
import type { DashboardStats, RecommendationHistoryItem, TaskItem } from '@/types/dashboard';

import styles from './page.module.css';

const currency = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 });

export default function DashboardPage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [recommendationHistory, setRecommendationHistory] = useState<RecommendationHistoryItem[]>([]);
  const [taskDrafts, setTaskDrafts] = useState<Record<number, { due_date: string; priority: TaskItem['priority'] }>>({});
  const [fatalError, setFatalError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();

  function loadDashboard() {
    return Promise.all([
      fetchJson<DashboardStats>('/dashboard/stats'),
      fetchJson<RecommendationHistoryItem[]>('/recommendations/history'),
    ]).then(([dashboardStats, history]) => {
      setFatalError(null);
      setStats(dashboardStats);
      setRecommendationHistory(history.slice(0, 4));
      setTaskDrafts(
        Object.fromEntries(
          dashboardStats.due_today_tasks.map((task) => [
            task.id,
            { due_date: toDateTimeLocal(task.due_date), priority: task.priority },
          ]),
        ),
      );
    });
  }

  useEffect(() => {
    loadDashboard().catch((err: Error) => setFatalError(err.message));
  }, []);

  async function updateRecommendationState(recommendation: DashboardStats['recommendations'][number], status: 'done' | 'snoozed' | 'not_relevant') {
    setBusyId(recommendation.id);
    try {
      await updateJson(`/recommendations/${recommendation.id}/state`, {
        status,
        snooze_hours: status === 'snoozed' ? 4 : undefined,
        recommendation_type: recommendation.recommendation_type,
        title: recommendation.title,
        reason: recommendation.reason,
        related_entity_type: recommendation.related_entity_type,
        related_entity_id: recommendation.related_entity_id,
        entity_label: recommendation.entity_label,
        action_path: recommendation.action_path,
        suggested_prompt: recommendation.suggested_prompt,
        source_signals: recommendation.source_signals,
      });
      await loadDashboard();
      notifySuccess(status === 'done' ? 'Recommendation completed.' : status === 'not_relevant' ? 'Recommendation dismissed.' : 'Recommendation snoozed for four hours.');
    } catch (err) {
      notifyError(err instanceof Error ? err.message : 'Unable to update recommendation.');
    } finally {
      setBusyId(null);
    }
  }

  async function completeTask(taskId: number) {
    setBusyId(`task-${taskId}`);
    try {
      await updateJson(`/tasks/${taskId}`, { status: 'completed' });
      await loadDashboard();
      notifySuccess('Task completed.');
    } catch (err) {
      notifyError(err instanceof Error ? err.message : 'Unable to complete task.');
    } finally {
      setBusyId(null);
    }
  }

  async function saveTask(task: TaskItem) {
    const draft = taskDrafts[task.id];
    if (!draft) return;
    setBusyId(`task-save-${task.id}`);
    try {
      await updateJson(`/tasks/${task.id}`, {
        due_date: new Date(draft.due_date).toISOString(),
        priority: draft.priority,
      });
      await loadDashboard();
      notifySuccess(`Updated ${task.title}.`);
    } catch (err) {
      notifyError(err instanceof Error ? err.message : 'Unable to update task.');
    } finally {
      setBusyId(null);
    }
  }

  async function refreshWatch(watchId: string) {
    setBusyId(`watch-${watchId}`);
    try {
      await sendJson(`/mls/watches/${watchId}/refresh`, {});
      await loadDashboard();
      notifySuccess('MLS watch refreshed.');
    } catch (err) {
      notifyError(err instanceof Error ? err.message : 'Unable to refresh watch.');
    } finally {
      setBusyId(null);
    }
  }

  async function createRecoveryTaskForDeal(deal: DashboardStats['at_risk_deals'][number]) {
    setBusyId(`deal-${deal.id}`);
    try {
      await sendJson<{ id: number; title: string }>('/tasks', {
        title: `Recover ${deal.client_name || deal.title}`,
        due_date: new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
        priority: deal.at_risk ? 'high' : 'medium',
        status: 'open',
        review_state: 'new',
        related_entity_type: deal.lead_id ? 'lead' : deal.listing_id ? 'listing' : 'pipeline',
        related_entity_id: deal.lead_id ?? deal.listing_id ?? deal.id,
        origin_type: deal.recommendations?.[0] ? 'recommendation' : 'pipeline',
        origin_id: deal.recommendations?.[0]?.id ?? null,
        origin_title: deal.recommendations?.[0]?.title ?? `Recover ${deal.client_name || deal.title}`,
        origin_action_path: dealPath(deal),
        notes: deal.next_action || `Review ${deal.title} and move the deal forward.`,
      });
      await loadDashboard();
      notifySuccess(`Recovery task created for ${deal.client_name || deal.title}.`);
    } catch (err) {
      notifyError(err instanceof Error ? err.message : 'Unable to create recovery task.');
    } finally {
      setBusyId(null);
    }
  }

  if (fatalError) {
    return <main className={styles.state}>Dashboard unavailable: {fatalError}</main>;
  }

  if (!stats) {
    return <main className={styles.state}>Loading dashboard...</main>;
  }

  const metricCards = [
    { label: 'Priorities', value: stats.recommendations.length.toString(), detail: `${stats.hot_leads.length} hot leads need attention` },
    { label: 'Due today', value: stats.due_today_tasks.length.toString(), detail: `${stats.notifications.length} background alerts` },
    { label: 'Pipeline', value: currency.format(stats.metrics.pipeline_value), detail: `${stats.at_risk_deals.length} deals need recovery` },
  ];

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
      <section className={styles.hero}>
        <div>
          <div className={styles.eyebrow}>Daily Focus</div>
          <h1 className={styles.title}>Start with what needs action now.</h1>
          <p className={styles.subtitle}>
            The dashboard stays intentionally light: priorities first, task follow-through second, and everything else available on demand.
          </p>
        </div>
        <div className={styles.heroActions}>
          <Link href="/command-center" className={styles.primaryAction}>Open Assistant</Link>
          <Link href="/leads" className={styles.secondaryAction}>Open Leads</Link>
          <Link href="/tasks" className={styles.secondaryAction}>Review Tasks</Link>
        </div>
      </section>

      <section className={styles.metricGrid}>
        {metricCards.map((card) => (
          <article key={card.label} className={styles.metricCard}>
            <div className={styles.metricLabel}>{card.label}</div>
            <div className={styles.metricValue}>{card.value}</div>
            <div className={styles.metricDetail}>{card.detail}</div>
          </article>
        ))}
      </section>

      <section className={styles.actionGrid}>
        <div className={styles.panel}>
          <div className={styles.panelHeader}>
            <h2>Assistant priorities</h2>
            <span>{stats.recommendations.length} live</span>
          </div>
          <div className={styles.recommendationList}>
            {stats.recommendations.slice(0, 5).map((recommendation) => (
              <RecommendationCard
                key={recommendation.id}
                recommendation={recommendation}
                actionLabel={recommendation.cta_label ?? 'Open'}
                actionHref={recommendation.action_path ?? undefined}
                secondaryActionLabel="Snooze"
                onSecondaryAction={() => updateRecommendationState(recommendation, 'snoozed')}
                tertiaryActionLabel="Dismiss"
                onTertiaryAction={() => updateRecommendationState(recommendation, 'not_relevant')}
                disabled={busyId === recommendation.id}
              />
            ))}
          </div>
        </div>

        <div className={styles.sideStack}>
          <section className={styles.panel}>
            <div className={styles.panelHeader}>
              <h2>Due today</h2>
              <span>{stats.due_today_tasks.length} tasks</span>
            </div>
            <div className={styles.leadList}>
              {stats.due_today_tasks.map((task) => (
                <div key={task.id} className={styles.taskRowAction}>
                  <TimelineItem
                    title={task.title}
                    description={task.notes || `${task.priority} priority ${task.related_entity_type} task`}
                    meta={new Date(task.due_date).toLocaleString()}
                  />
                  <div className={styles.inlineTaskEditor}>
                    <input
                      type="datetime-local"
                      className={styles.inlineInput}
                      value={taskDrafts[task.id]?.due_date ?? ''}
                      onChange={(event) =>
                        setTaskDrafts((current) => ({
                          ...current,
                          [task.id]: { due_date: event.target.value, priority: current[task.id]?.priority ?? task.priority },
                        }))
                      }
                    />
                    <div className={styles.taskActions}>
                      <Link href={taskPath(task)} className={styles.inlineLink}>Open</Link>
                      <button type="button" className={styles.secondaryAction} onClick={() => saveTask(task)} disabled={busyId === `task-save-${task.id}`}>Save</button>
                      <button type="button" className={styles.secondaryAction} onClick={() => completeTask(task.id)} disabled={busyId === `task-${task.id}`}>Done</button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className={styles.panel}>
            <div className={styles.panelHeader}>
              <h2>Hot leads</h2>
              <span>{stats.hot_leads.length} act now</span>
            </div>
            <div className={styles.leadList}>
              {stats.hot_leads.slice(0, 5).map((lead) => (
                <article key={lead.id} className={styles.leadRow}>
                  <div>
                    <div className={styles.leadName}>{lead.name}</div>
                    <div className={styles.leadMeta}>{lead.next_best_action || lead.property_address}</div>
                  </div>
                  <div className={styles.leadRight}>
                    <ScoreBadge value={lead.heat_score} variant={lead.heat_score} />
                  </div>
                </article>
              ))}
            </div>
          </section>
        </div>
      </section>

      <section className={styles.panel}>
        <div className={styles.panelHeader}>
          <h2>Featured listings</h2>
          <span>{stats.total_listings} total</span>
        </div>
        <div className={styles.listingGrid}>
          {stats.featured_listings.map((listing) => (
            <Link key={listing.id} href={`/listings/${listing.id}`} className={styles.linkReset}>
              <PropertyCard {...listing} />
            </Link>
          ))}
        </div>
      </section>

      <details className={styles.panel}>
        <summary className={styles.disclosureSummary}>More signals</summary>
        <section className={styles.contentGrid}>
          <section className={styles.panel}>
            <div className={styles.panelHeader}>
              <h2>MLS watch alerts</h2>
              <span>{stats.mls_watch_summaries.length} watches</span>
            </div>
            <div className={styles.leadList}>
              {stats.mls_watch_summaries.length ? stats.mls_watch_summaries.map((watch) => (
                <article key={watch.id} className={styles.leadRow}>
                  <div>
                    <div className={styles.leadName}>{watch.name}</div>
                    <div className={styles.leadMeta}>{watch.result_count} listings · {watch.high_fit_count} high-fit matches</div>
                  </div>
                  <div className={styles.taskActions}>
                    <Link href="/mls" className={styles.inlineLink}>Open</Link>
                    <button type="button" className={styles.secondaryAction} onClick={() => refreshWatch(watch.id)} disabled={busyId === `watch-${watch.id}`}>Refresh</button>
                  </div>
                </article>
              )) : <div className={styles.helperText}>No active MLS watches yet.</div>}
            </div>
          </section>

          <div className={styles.sideStack}>
            <section className={styles.panel}>
              <div className={styles.panelHeader}>
                <h2>At-risk deals</h2>
                <span>{stats.at_risk_deals.length}</span>
              </div>
              <div className={styles.leadList}>
                {stats.at_risk_deals.map((deal) => (
                  <div key={deal.id} className={styles.taskRowAction}>
                    <TimelineItem title={deal.title} description={deal.next_action || 'No next action logged yet.'} meta={currency.format(deal.deal_value)} />
                    <div className={styles.taskActions}>
                      <Link href={dealPath(deal)} className={styles.inlineLink}>Open</Link>
                      <button type="button" className={styles.secondaryAction} onClick={() => createRecoveryTaskForDeal(deal)} disabled={busyId === `deal-${deal.id}`}>Recovery task</button>
                    </div>
                  </div>
                ))}
              </div>
            </section>

            <section className={styles.panel}>
              <div className={styles.panelHeader}>
                <h2>Resolved recently</h2>
                <span>{recommendationHistory.length}</span>
              </div>
              <div className={styles.leadList}>
                {recommendationHistory.length ? recommendationHistory.map((item) => (
                  <article key={`${item.id}-${item.updated_at ?? item.acknowledged_at ?? 'na'}`} className={styles.leadRow}>
                    <div>
                      <div className={styles.leadName}>{item.title || item.id}</div>
                      <div className={styles.leadMeta}>{item.reason || 'No reason stored.'}</div>
                    </div>
                  </article>
                )) : <div className={styles.helperText}>Resolved recommendations will show here.</div>}
              </div>
            </section>
          </div>
        </section>
      </details>
    </main>
  );
}

function toDateTimeLocal(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  const offset = date.getTimezoneOffset();
  const local = new Date(date.getTime() - offset * 60 * 1000);
  return local.toISOString().slice(0, 16);
}

function taskPath(task: TaskItem) {
  if (task.related_entity_type === 'lead' && task.related_entity_id) return `/leads/${task.related_entity_id}`;
  if (task.related_entity_type === 'listing' && task.related_entity_id) return `/listings/${task.related_entity_id}`;
  return '/pipeline';
}

function dealPath(deal: DashboardStats['at_risk_deals'][number]) {
  if (deal.lead_id) return `/leads/${deal.lead_id}`;
  if (deal.listing_id) return `/listings/${deal.listing_id}`;
  return '/pipeline';
}
