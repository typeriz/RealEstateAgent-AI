'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';

import NotificationItem from '@/components/ui/NotificationItem';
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
    ])
      .then(([dashboardStats, history]) => {
        setFatalError(null);
        setStats(dashboardStats);
        setRecommendationHistory(history.slice(0, 6));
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
      notifySuccess(
        status === 'done'
          ? 'Recommendation completed.'
          : status === 'not_relevant'
            ? 'Recommendation dismissed.'
            : 'Recommendation snoozed for four hours.',
      );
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
    if (!draft) {
      return;
    }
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

  async function dismissNotification(notificationId: string) {
    setBusyId(`notification-${notificationId}`);
    try {
      await sendJson(`/notifications/${notificationId}/dismiss`, {});
      await loadDashboard();
      notifySuccess('Notification dismissed.');
    } catch (err) {
      notifyError(err instanceof Error ? err.message : 'Unable to dismiss notification.');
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
    { label: 'Active Listings', value: stats.metrics.active_listings.toString(), detail: `${stats.pending_listings} pending inventory` },
    { label: 'New Leads', value: stats.metrics.new_leads.toString(), detail: `${stats.total_leads} total active leads` },
    { label: 'Pending Deals', value: stats.metrics.pending_deals.toString(), detail: `${stats.pipeline_items.length} pipeline cards` },
    { label: 'Pipeline Value', value: currency.format(stats.metrics.pipeline_value), detail: `${stats.metrics.tasks_due_today} tasks due today` },
  ];

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
      <section className={styles.hero}>
        <div>
          <div className={styles.eyebrow}>Broker Dashboard</div>
          <h1 className={styles.title}>Operate your listings, leads, deals, and follow-up work from one surface.</h1>
          <p className={styles.subtitle}>
            RealEstateAgent AI keeps today&apos;s priorities visible with live recommendations, hot leads, at-risk deals, and due-now client work.
          </p>
        </div>
        <div className={styles.heroActions}>
          <Link href="/workspace" className={styles.primaryAction}>Manage Listings</Link>
          <Link href="/pipeline" className={styles.secondaryAction}>Open Pipeline</Link>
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
            <h2>Assistant Priorities</h2>
            <span>{stats.recommendations.length} priorities</span>
          </div>
          <div className={styles.recommendationList}>
            {stats.recommendations.map((recommendation) => (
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

        <section className={styles.panel}>
          <div className={styles.panelHeader}>
            <h2>Smart Notifications</h2>
            <span>{stats.notifications.length} alerts</span>
          </div>
          <div className={styles.leadList}>
            {stats.notifications.map((notification) => (
              <div key={notification.id} className={styles.taskRowAction}>
                <NotificationItem
                  notification={notification}
                  actionLabel={notification.action_path ? 'Open' : 'Mark Read'}
                  actionHref={notification.action_path ?? undefined}
                  secondaryActionLabel="Dismiss"
                  onSecondaryAction={() => dismissNotification(notification.id)}
                />
              </div>
            ))}
          </div>
        </section>
      </section>

      <section className={styles.actionGrid}>
        <section className={styles.panel}>
          <div className={styles.panelHeader}>
            <h2>MLS Watch Alerts</h2>
            <span>{stats.mls_watch_summaries.length} watches</span>
          </div>
          <div className={styles.leadList}>
            {stats.mls_watch_summaries.length ? (
              stats.mls_watch_summaries.map((watch) => (
                <article key={watch.id} className={styles.leadRow}>
                  <div>
                    <div className={styles.leadName}>{watch.name}</div>
                    <div className={styles.leadMeta}>{watch.result_count} listings · {watch.high_fit_count} high-fit matches</div>
                    <div className={styles.leadMeta}>Cache {watch.cache_status ?? 'empty'} · {watch.event_count ?? 0} events</div>
                  </div>
                  <div className={styles.leadRight}>
                    <Link href="/mls" className={styles.secondaryAction}>Open MLS</Link>
                    <button
                      type="button"
                      className={styles.secondaryAction}
                      onClick={() => refreshWatch(watch.id)}
                      disabled={busyId === `watch-${watch.id}`}
                    >
                      Refresh
                    </button>
                  </div>
                </article>
              ))
            ) : (
              <div className={styles.helperText}>Save MLS searches to turn them into active watches and match alerts.</div>
            )}
          </div>
        </section>

        <section className={styles.panel}>
          <div className={styles.panelHeader}>
            <h2>Buyer Match Feed</h2>
            <span>{stats.mls_buyer_matches.length} live matches</span>
          </div>
          <div className={styles.leadList}>
            {stats.mls_buyer_matches.length ? (
              stats.mls_buyer_matches.map((match) => (
                <article key={`${match.mls_id}-${match.lead_id}`} className={styles.leadRow}>
                  <div>
                    <div className={styles.leadName}>{match.address}</div>
                    <div className={styles.leadMeta}>{match.lead_name} · {currency.format(match.list_price || 0)}</div>
                  </div>
                  <div className={styles.leadRight}>
                    <ScoreBadge value={`${match.score}/100`} variant={match.priority} />
                    <div className={styles.leadMeta}>{match.source_view_name || 'MLS'}</div>
                  </div>
                </article>
              ))
            ) : (
              <div className={styles.helperText}>No high-confidence MLS buyer matches are active yet.</div>
            )}
          </div>
        </section>
      </section>

      <section className={styles.contentGrid}>
        <div className={styles.panel}>
          <div className={styles.panelHeader}>
            <h2>Featured Listings</h2>
            <span>{stats.total_listings} total</span>
          </div>
          <div className={styles.listingGrid}>
            {stats.featured_listings.map((listing) => (
              <Link key={listing.id} href={`/listings/${listing.id}`} className={styles.linkReset}>
                <PropertyCard {...listing} />
              </Link>
            ))}
          </div>
        </div>

        <div className={styles.sideStack}>
          <section className={styles.panel}>
            <div className={styles.panelHeader}>
              <h2>Due Today</h2>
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
                    <select
                      className={styles.inlineSelect}
                      value={taskDrafts[task.id]?.priority ?? task.priority}
                      onChange={(event) =>
                        setTaskDrafts((current) => ({
                          ...current,
                          [task.id]: { due_date: current[task.id]?.due_date ?? toDateTimeLocal(task.due_date), priority: event.target.value as TaskItem['priority'] },
                        }))
                      }
                    >
                      <option value="low">low</option>
                      <option value="medium">medium</option>
                      <option value="high">high</option>
                    </select>
                    <div className={styles.taskActions}>
                      <Link href={taskPath(task)} className={styles.inlineLink}>Open</Link>
                      <button type="button" className={styles.secondaryAction} onClick={() => saveTask(task)} disabled={busyId === `task-save-${task.id}`}>
                        Save
                      </button>
                      <button type="button" className={styles.secondaryAction} onClick={() => completeTask(task.id)} disabled={busyId === `task-${task.id}`}>
                        Done
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className={styles.panel}>
            <div className={styles.panelHeader}>
              <h2>Hot Leads</h2>
              <span>{stats.hot_leads.length} act now</span>
            </div>
            <div className={styles.leadList}>
              {stats.hot_leads.map((lead) => (
                <article key={lead.id} className={styles.leadRow}>
                  <div>
                    <div className={styles.leadName}>{lead.name}</div>
                    <div className={styles.leadMeta}>{lead.next_best_action || lead.property_address}</div>
                  </div>
                  <div className={styles.leadRight}>
                    <ScoreBadge value={lead.heat_score} variant={lead.heat_score} />
                    <div className={styles.leadMeta}>{lead.stage}</div>
                  </div>
                </article>
              ))}
            </div>
          </section>

          <section className={styles.panel}>
            <div className={styles.panelHeader}>
              <h2>At-Risk Deals</h2>
              <span>{stats.at_risk_deals.length} watchlist</span>
            </div>
            <div className={styles.leadList}>
              {stats.at_risk_deals.map((deal) => (
                <div key={deal.id} className={styles.taskRowAction}>
                  <TimelineItem
                    title={deal.title}
                    description={deal.next_action || 'No next action logged yet.'}
                    meta={`${deal.confidence_label ?? 'watch closely'} · ${currency.format(deal.deal_value)}`}
                  />
                  <div className={styles.taskActions}>
                    <Link href={dealPath(deal)} className={styles.inlineLink}>Open Deal</Link>
                    <button
                      type="button"
                      className={styles.secondaryAction}
                      onClick={() => createRecoveryTaskForDeal(deal)}
                      disabled={busyId === `deal-${deal.id}`}
                    >
                      Recovery Task
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className={styles.panel}>
            <div className={styles.panelHeader}>
              <h2>Recently Resolved</h2>
              <span>{recommendationHistory.length} recorded</span>
            </div>
            <div className={styles.leadList}>
              {recommendationHistory.length ? recommendationHistory.map((item) => (
                <article key={`${item.id}-${item.updated_at ?? item.acknowledged_at ?? 'na'}`} className={styles.leadRow}>
                  <div>
                    <div className={styles.leadName}>{item.title || item.id}</div>
                    <div className={styles.leadMeta}>{item.reason || 'No reason stored.'}</div>
                    <div className={styles.leadMeta}>
                      {item.resolved_task_title ? `Resolved with ${item.resolved_task_title}` : item.last_action || item.status || 'handled'}
                    </div>
                  </div>
                  <div className={styles.leadRight}>
                    <ScoreBadge value={item.last_action || item.status || 'done'} variant={(item.last_action === 'snoozed' || item.status === 'snoozed') ? 'medium' : 'high'} />
                    {item.resolution_path ? <Link href={item.resolution_path} className={styles.inlineLink}>Open</Link> : item.action_path ? <Link href={item.action_path} className={styles.inlineLink}>Record</Link> : null}
                  </div>
                </article>
              )) : <div className={styles.helperText}>Resolved recommendations will show up here once tasks or direct actions clear them.</div>}
            </div>
          </section>
        </div>
      </section>
    </main>
  );
}

function toDateTimeLocal(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return '';
  }
  const offset = date.getTimezoneOffset();
  const local = new Date(date.getTime() - offset * 60 * 1000);
  return local.toISOString().slice(0, 16);
}

function taskPath(task: TaskItem) {
  if (task.related_entity_type === 'lead' && task.related_entity_id) {
    return `/leads/${task.related_entity_id}`;
  }
  if (task.related_entity_type === 'listing' && task.related_entity_id) {
    return `/listings/${task.related_entity_id}`;
  }
  return '/pipeline';
}

function dealPath(deal: DashboardStats['at_risk_deals'][number]) {
  if (deal.lead_id) {
    return `/leads/${deal.lead_id}`;
  }
  if (deal.listing_id) {
    return `/listings/${deal.listing_id}`;
  }
  return '/pipeline';
}
