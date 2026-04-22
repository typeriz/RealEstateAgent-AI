'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useMemo, useState } from 'react';
import { LayoutGroup, motion } from 'framer-motion';

import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { fetchJson, sendJson, updateJson } from '@/lib/api';
import { formatCurrencyValue, getClientLocale } from '@/lib/locale';
import type {
  DashboardStats,
  MlsWatchSummary,
  Notification,
  Recommendation,
  RecommendationHistoryItem,
  TaskItem,
} from '@/types/dashboard';

import styles from './page.module.css';

type DashboardQueue = 'priorities' | 'due_today' | 'hot_leads' | 'at_risk' | 'listings' | 'signals';

type QueueItem =
  | {
      key: string;
      kind: 'recommendation';
      title: string;
      supporting: string;
      preview: string;
      meta: string;
      chip: string;
      data: Recommendation;
    }
  | {
      key: string;
      kind: 'task';
      title: string;
      supporting: string;
      preview: string;
      meta: string;
      chip: string;
      data: TaskItem;
    }
  | {
      key: string;
      kind: 'lead';
      title: string;
      supporting: string;
      preview: string;
      meta: string;
      chip: string;
      data: DashboardStats['hot_leads'][number];
    }
  | {
      key: string;
      kind: 'deal';
      title: string;
      supporting: string;
      preview: string;
      meta: string;
      chip: string;
      data: DashboardStats['at_risk_deals'][number];
    }
  | {
      key: string;
      kind: 'listing';
      title: string;
      supporting: string;
      preview: string;
      meta: string;
      chip: string;
      data: DashboardStats['featured_listings'][number];
    }
  | {
      key: string;
      kind: 'notification';
      title: string;
      supporting: string;
      preview: string;
      meta: string;
      chip: string;
      data: Notification;
    }
  | {
      key: string;
      kind: 'watch';
      title: string;
      supporting: string;
      preview: string;
      meta: string;
      chip: string;
      data: MlsWatchSummary;
    };

function formatCurrency(value: unknown) {
  return formatCurrencyValue(value, getClientLocale());
}

const queueDefinitions: Array<{ id: DashboardQueue; label: string; hint: string }> = [
  { id: 'priorities', label: 'Priorities', hint: 'Live assistant recommendations.' },
  { id: 'due_today', label: 'Due Today', hint: 'Tasks needing same-day follow-through.' },
  { id: 'hot_leads', label: 'Hot Leads', hint: 'Leads most likely to move now.' },
  { id: 'at_risk', label: 'At-Risk Deals', hint: 'Deals needing recovery work.' },
  { id: 'listings', label: 'Listings', hint: 'Featured inventory worth surfacing.' },
  { id: 'signals', label: 'Signals', hint: 'Notifications and MLS watch prompts.' },
];

const sampleLeadPayload = {
  name: 'Jordan Lee',
  phone: '510-555-0199',
  email: 'jordan.lee@example.com',
  budget: 1450000,
  preferences: ['3 bed', 'home office', 'yard'],
  notes: 'Created from dashboard onboarding to explore the first-run workflow.',
  lead_message: 'Hi, I am relocating this summer and want to tour move-in ready homes in Fremont.',
};

const dashboardSpring = {
  type: 'spring',
  stiffness: 320,
  damping: 28,
  mass: 0.82,
} as const;
const shouldAnimateDashboard = process.env.NODE_ENV !== 'test';

export default function DashboardPage() {
  const router = useRouter();
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [recommendationHistory, setRecommendationHistory] = useState<RecommendationHistoryItem[]>([]);
  const [taskDrafts, setTaskDrafts] = useState<Record<number, { due_date: string; priority: TaskItem['priority']; notes: string }>>({});
  const [fatalError, setFatalError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [creatingSampleLead, setCreatingSampleLead] = useState(false);
  const [activeDashboardQueue, setActiveDashboardQueue] = useState<DashboardQueue>('priorities');
  const [selectedDashboardItem, setSelectedDashboardItem] = useState<string | null>(null);
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();

  function loadDashboard() {
    return Promise.all([
      fetchJson<DashboardStats>('/dashboard/stats'),
      fetchJson<RecommendationHistoryItem[]>('/recommendations/history'),
    ]).then(([dashboardStats, history]) => {
      setFatalError(null);
      setStats(dashboardStats);
      setRecommendationHistory(history.slice(0, 3));
      setTaskDrafts(
        Object.fromEntries(
          dashboardStats.due_today_tasks.map((task) => [
            task.id,
            {
              due_date: toDateTimeLocal(task.due_date),
              priority: task.priority,
              notes: task.notes ?? '',
            },
          ]),
        ),
      );
    });
  }

  useEffect(() => {
    loadDashboard().catch((error: Error) => setFatalError(error.message));
  }, []);

  const queueItems = useMemo<Record<DashboardQueue, QueueItem[]>>(() => {
    if (!stats) {
      return {
        priorities: [],
        due_today: [],
        hot_leads: [],
        at_risk: [],
        listings: [],
        signals: [],
      };
    }

    const priorities = stats.recommendations.map((recommendation) => ({
      key: `recommendation:${recommendation.id}`,
      kind: 'recommendation' as const,
      title: recommendation.title,
      supporting: recommendation.entity_label || humanizeRecommendationTarget(recommendation),
      preview: recommendation.reason,
      meta: humanizePriority(recommendation.priority),
      chip: recommendation.priority,
      data: recommendation,
    }));

    const dueToday = stats.due_today_tasks.map((task) => ({
      key: `task:${task.id}`,
      kind: 'task' as const,
      title: task.title,
      supporting: buildTaskSupportLine(task),
      preview: task.notes || `${humanizePriority(task.priority)} task`,
      meta: formatDueLabel(task.due_date),
      chip: task.status === 'completed' ? 'Completed' : task.status === 'in_progress' ? 'In Progress' : 'Open',
      data: task,
    }));

    const hotLeads = stats.hot_leads.map((lead) => ({
      key: `lead:${lead.id}`,
      kind: 'lead' as const,
      title: lead.name,
      supporting: [lead.email, lead.phone, lead.source].filter(Boolean).join(' • ') || 'Lead record',
      preview: lead.next_best_action || lead.ai_summary || lead.latest_message_preview || 'No next step logged yet.',
      meta: lead.reply_needed ? 'Reply needed' : 'Active lead',
      chip: lead.heat_score,
      data: lead,
    }));

    const atRiskDeals = stats.at_risk_deals.map((deal) => ({
      key: `deal:${deal.id}`,
      kind: 'deal' as const,
      title: deal.client_name || deal.title,
      supporting: deal.client_name ? deal.title : sentenceCase(deal.stage),
      preview: deal.next_action || 'No next action logged yet.',
      meta: formatCurrency(deal.deal_value),
      chip: deal.at_risk ? 'At risk' : 'Watch',
      data: deal,
    }));

    const listings = stats.featured_listings.map((listing) => ({
      key: `listing:${listing.id}`,
      kind: 'listing' as const,
      title: listing.address,
      supporting: [listing.city, listing.neighborhood, listing.property_type].filter(Boolean).join(' • '),
      preview: `${formatCurrency(listing.price)} • ${listing.beds} bd • ${listing.baths} ba • ${listing.sqft.toLocaleString()} sqft`,
      meta: sentenceCase(listing.status),
      chip: listing.status,
      data: listing,
    }));

    const signals = [
      ...stats.notifications.map((notification) => ({
        key: `notification:${notification.id}`,
        kind: 'notification' as const,
        title: notification.title,
        supporting: sentenceCase(notification.type),
        preview: notification.message,
        meta: formatShortDateTime(notification.created_at),
        chip: notification.priority,
        data: notification,
      })),
      ...stats.mls_watch_summaries.map((watch) => ({
        key: `watch:${watch.id}`,
        kind: 'watch' as const,
        title: watch.name,
        supporting: `${watch.result_count} listings • ${watch.high_fit_count} high-fit matches`,
        preview: `Cache ${watch.cache_status ?? 'empty'} • ${watch.watch_status ?? 'inactive'}`,
        meta: watch.last_refreshed_at ? formatShortDateTime(watch.last_refreshed_at) : 'Not refreshed yet',
        chip: 'MLS',
        data: watch,
      })),
    ];

    return {
      priorities,
      due_today: dueToday,
      hot_leads: hotLeads,
      at_risk: atRiskDeals,
      listings,
      signals,
    };
  }, [stats]);

  const queueCounts = useMemo(
    () =>
      Object.fromEntries(queueDefinitions.map((queue) => [queue.id, queueItems[queue.id].length])) as Record<DashboardQueue, number>,
    [queueItems],
  );

  const activeItems = queueItems[activeDashboardQueue];
  const selectedItem = activeItems.find((item) => item.key === selectedDashboardItem) ?? activeItems[0] ?? null;

  useEffect(() => {
    if (!activeItems.length) {
      setSelectedDashboardItem(null);
      return;
    }
    if (!selectedDashboardItem || !activeItems.some((item) => item.key === selectedDashboardItem)) {
      setSelectedDashboardItem(activeItems[0].key);
    }
  }, [activeItems, selectedDashboardItem]);

  const hasNoDashboardData = Boolean(
    stats
    && stats.recommendations.length === 0
    && stats.due_today_tasks.length === 0
    && stats.hot_leads.length === 0
    && stats.at_risk_deals.length === 0
    && stats.featured_listings.length === 0
    && stats.notifications.length === 0
    && stats.mls_watch_summaries.length === 0
    && recommendationHistory.length === 0
    && stats.total_leads === 0
    && stats.total_listings === 0
    && stats.total_investments === 0
  );

  async function createSampleLead() {
    setCreatingSampleLead(true);
    try {
      await sendJson('/leads/intake', {
        source: 'manual',
        sequence_template_id: null,
        payload: sampleLeadPayload,
      });
      await loadDashboard();
      notifySuccess('Sample lead created. Opening Leads so you can review the inbox.');
      router.push('/leads');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to create a sample lead.');
    } finally {
      setCreatingSampleLead(false);
    }
  }

  async function updateRecommendationState(recommendation: Recommendation, status: 'done' | 'snoozed' | 'not_relevant') {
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
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to update recommendation.');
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
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to complete task.');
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
        notes: draft.notes || null,
      });
      await loadDashboard();
      notifySuccess(`Updated ${task.title}.`);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to update task.');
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
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to refresh watch.');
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
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to create recovery task.');
    } finally {
      setBusyId(null);
    }
  }

  if (fatalError) {
    return <main className={styles.state}>Dashboard unavailable: {fatalError}</main>;
  }

  if (!stats) {
    return <main className={styles.state}>Loading dashboard…</main>;
  }

  const nextOpenTask = stats.due_today_tasks.find((task) => task.status !== 'completed');
  const featuredRecommendation = stats.recommendations[0];
  const summaryCards = [
    {
      label: 'Priorities',
      value: featuredRecommendation?.title || (queueCounts.priorities > 0 ? `${queueCounts.priorities} live moves` : 'Board is clear'),
      detail: featuredRecommendation?.reason || 'Work the highest-signal recommendation first to keep the day moving.',
    },
    { label: 'Due today', value: String(queueCounts.due_today), detail: nextOpenTask ? nextOpenTask.title : 'No due-today tasks' },
    { label: 'Pipeline watch', value: formatCurrency(stats.metrics.pipeline_value), detail: `${queueCounts.at_risk} deals need recovery` },
  ];

  const activeQueue = queueDefinitions.find((queue) => queue.id === activeDashboardQueue) ?? queueDefinitions[0];
  const visibleItems = activeItems.slice(0, 5);

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />

      <section className={styles.workspaceBar}>
        <div className={styles.titleBlock}>
          <div className={styles.eyebrow}>Dashboard</div>
          <h1 className={styles.title}>Daily triage</h1>
          <p className={styles.subtitle}>Work your day from one queue at a time. Clear the next move, then keep momentum.</p>
        </div>
        <div className={styles.contextLabel}>{new Date().toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' })}</div>
        <div className={styles.workspaceActions}>
          <Link href="/command-center" className={styles.buttonPrimary}>Open Assistant</Link>
          <Link href="/leads" className={styles.buttonSecondary}>Open Leads</Link>
          <Link href="/tasks" className={styles.buttonSecondary}>Open Tasks</Link>
        </div>
      </section>

      {hasNoDashboardData ? (
        <section className={styles.onboardingPanel}>
          <div className={styles.panelHeaderCompact}>
            <div>
              <div className={styles.panelEyebrow}>First Run</div>
              <h2 className={styles.panelTitle}>Set up one live workflow before triage starts</h2>
              <p className={styles.panelDescription}>
                Daily triage becomes useful after the first lead, task, or recommendation exists. Start with one lead and the queues will populate automatically.
              </p>
            </div>
          </div>
          <div className={styles.onboardingGrid}>
            <article className={styles.onboardingCard}>
              <span className={styles.summaryLabel}>Primary path</span>
              <strong className={styles.onboardingTitle}>Add the first lead manually</strong>
              <p className={styles.summaryDetail}>Create one real inquiry, then return here to work the queue, history, and next-step recommendations.</p>
            </article>
            <article className={styles.onboardingCard}>
              <span className={styles.summaryLabel}>Fast demo</span>
              <strong className={styles.onboardingTitle}>Load a realistic sample lead</strong>
              <p className={styles.summaryDetail}>Use a safe demo lead to test reply drafting, follow-up tasks, and the lead inbox without touching production data.</p>
            </article>
            <article className={styles.onboardingCard}>
              <span className={styles.summaryLabel}>Bulk setup</span>
              <strong className={styles.onboardingTitle}>Import data after the first walkthrough</strong>
              <p className={styles.summaryDetail}>Once the first workflow makes sense, bring in a CSV or open Assistant to guide a safer batch import.</p>
            </article>
          </div>
          <div className={styles.detailActions}>
            <Link href="/leads" className={styles.buttonPrimary}>Add First Lead</Link>
            <button type="button" className={styles.buttonSecondary} onClick={() => void createSampleLead()} disabled={creatingSampleLead}>
              {creatingSampleLead ? 'Creating Sample Lead...' : 'Create Sample Lead'}
            </button>
          </div>
        </section>
      ) : (
        <>
      <section className={styles.summaryRow} aria-label="Daily summary">
        {summaryCards.map((card, index) => (
          <motion.article
            key={card.label}
            className={`${styles.summaryCard} ${card.label === 'Priorities' ? styles.summaryHero : ''}`}
            initial={shouldAnimateDashboard ? { opacity: 0, y: 12 } : false}
            animate={{ opacity: 1, y: 0 }}
            transition={shouldAnimateDashboard ? { ...dashboardSpring, delay: index * 0.03 } : { duration: 0 }}
          >
            <span className={styles.summaryLabel}>{card.label}</span>
            <strong className={styles.summaryValue}>{card.value}</strong>
            <span className={styles.summaryDetail}>{card.detail}</span>
          </motion.article>
        ))}
      </section>

      <section className={styles.workspaceLayout}>
        <aside className={styles.navigationRail}>
          <section className={styles.surfaceCard}>
            <div className={styles.panelHeaderCompact}>
              <div>
                <div className={styles.panelEyebrow}>Queue</div>
                <h2 className={styles.panelTitle}>Choose a queue</h2>
              </div>
            </div>
            <div className={styles.queueList}>
              <LayoutGroup id="dashboard-queues">
                {queueDefinitions.map((queue) => {
                  const active = activeDashboardQueue === queue.id;

                  return (
                    <button
                      key={queue.id}
                      type="button"
                      className={active ? styles.queueButtonActive : styles.queueButton}
                      aria-pressed={active}
                      onClick={() => setActiveDashboardQueue(queue.id)}
                    >
                      {active ? (
                        <motion.span
                          layoutId="dashboard-queue-active"
                          className={styles.queueButtonChrome}
                          transition={dashboardSpring}
                        />
                      ) : null}
                      <span className={styles.queueButtonContent}>
                        <div className={styles.queueButtonCopy}>
                          <span className={styles.queueLabel}>{queue.label}</span>
                          <span className={styles.queueHint}>{queue.hint}</span>
                        </div>
                        <span className={styles.queueCount}>{queueCounts[queue.id]}</span>
                      </span>
                    </button>
                  );
                })}
              </LayoutGroup>
            </div>
          </section>
        </aside>

        <section className={styles.queuePanel}>
          <section className={styles.surfaceCard}>
            <div className={styles.panelHeaderCompact}>
              <div>
                <div className={styles.panelEyebrow}>Active queue</div>
                <h2 className={styles.panelTitle}>{activeQueue.label}</h2>
                <p className={styles.panelDescription}>{activeQueue.hint}</p>
              </div>
              <div className={styles.panelMeta}>
                <span className={styles.panelCount}>{activeItems.length} items</span>
                {activeItems.length > visibleItems.length ? <span className={styles.queueMeta}>Showing first {visibleItems.length}</span> : null}
              </div>
            </div>

            {activeItems.length ? (
              <div className={styles.queueList}>
                {visibleItems.map((item) => (
                  <button
                    key={item.key}
                    type="button"
                    className={selectedItem?.key === item.key ? `${styles.queueRow} ${styles.queueRowActive}` : styles.queueRow}
                    aria-pressed={selectedItem?.key === item.key}
                    onClick={() => setSelectedDashboardItem(item.key)}
                  >
                    {selectedItem?.key === item.key ? (
                      <motion.span
                        layoutId="dashboard-item-active"
                        className={styles.queueRowChrome}
                        transition={dashboardSpring}
                      />
                    ) : null}
                    <div className={styles.queueRowHeader}>
                      <div className={styles.queueHeadline}>
                        <h3 className={styles.queueTitle}>{item.title}</h3>
                        <span className={styles.queueMeta}>{item.meta}</span>
                      </div>
                      <span className={styles.chip}>{item.chip}</span>
                    </div>
                    <div className={styles.queueSupporting}>{item.supporting}</div>
                    <p className={styles.queuePreview}>{item.preview}</p>
                  </button>
                ))}
              </div>
            ) : (
              <div className={styles.emptyState}>{emptyStateForQueue(activeDashboardQueue)}</div>
            )}
          </section>
        </section>

        <aside className={styles.detailRail}>
          <section className={`${styles.surfaceCard} ${styles.detailCard}`}>
            <motion.div
              key={selectedItem?.key ?? 'empty-detail'}
              initial={false}
              animate={shouldAnimateDashboard ? { opacity: [0.92, 1], y: [8, 0] } : { opacity: 1, y: 0 }}
              transition={shouldAnimateDashboard ? dashboardSpring : { duration: 0 }}
            >
              {selectedItem ? renderDetailCard(selectedItem, {
                busyId,
                taskDrafts,
                setTaskDrafts,
                saveTask,
                completeTask,
                updateRecommendationState,
                createRecoveryTaskForDeal,
                refreshWatch,
              }) : (
                <div className={styles.emptyDetailState}>
                  <div className={styles.panelEyebrow}>Context</div>
                  <h2 className={styles.panelTitle}>Select a queue item</h2>
                  <p className={styles.panelDescription}>Details stay here while the queue remains the primary work surface.</p>
                </div>
              )}
            </motion.div>
          </section>
        </aside>
      </section>

      <section className={styles.historySection}>
        <section className={`${styles.surfaceCard} ${styles.recapCard}`}>
          <div className={styles.historyBar}>
            <div className={styles.historyIntro}>
              <div className={styles.panelEyebrow}>Recap</div>
              <h2 className={styles.panelTitle}>Recent completions</h2>
              <p className={styles.panelDescription}>A light record of what closed. Open the assistant for a deeper review.</p>
            </div>
            <div className={styles.historyActions}>
              <span className={styles.panelCount}>{recommendationHistory.length} items</span>
              <Link href="/command-center" className={styles.buttonSecondary}>Open Assistant</Link>
            </div>
          </div>
          {recommendationHistory.length ? (
            <div className={styles.historyCompactList}>
              {recommendationHistory.map((item) => (
                <article key={`${item.id}-${item.updated_at ?? item.acknowledged_at ?? 'na'}`} className={styles.historyRow}>
                  <div className={styles.historyTitle}>{item.title || item.id}</div>
                  <div className={styles.historyMeta}>{item.reason || 'No reason stored.'}</div>
                </article>
              ))}
            </div>
          ) : (
            <div className={styles.emptyState}>Resolved recommendations will appear here.</div>
          )}
        </section>
      </section>
        </>
      )}
    </main>
  );
}

function renderDetailCard(
  item: QueueItem,
  actions: {
    busyId: string | null;
    taskDrafts: Record<number, { due_date: string; priority: TaskItem['priority']; notes: string }>;
    setTaskDrafts: React.Dispatch<React.SetStateAction<Record<number, { due_date: string; priority: TaskItem['priority']; notes: string }>>>;
    saveTask: (task: TaskItem) => Promise<void>;
    completeTask: (taskId: number) => Promise<void>;
    updateRecommendationState: (recommendation: Recommendation, status: 'done' | 'snoozed' | 'not_relevant') => Promise<void>;
    createRecoveryTaskForDeal: (deal: DashboardStats['at_risk_deals'][number]) => Promise<void>;
    refreshWatch: (watchId: string) => Promise<void>;
  },
) {
  if (item.kind === 'recommendation') {
    const recommendation = item.data;
    return (
      <>
        <div className={styles.panelHeaderCompact}>
          <div>
            <div className={styles.panelEyebrow}>Next step</div>
            <h2 className={styles.panelTitle}>{recommendation.title}</h2>
            <p className={styles.panelDescription}>{recommendation.reason}</p>
          </div>
        </div>
        <div className={styles.detailMetaStack}>
          <div className={styles.metaLine}>Focus: {recommendation.entity_label || humanizeRecommendationTarget(recommendation)}</div>
          {recommendation.source_signals?.length ? <div className={styles.metaLine}>Why now: {recommendation.source_signals.slice(0, 3).join(' • ')}</div> : null}
        </div>
        <div className={styles.detailActions}>
          {recommendation.action_path ? <Link href={recommendation.action_path} className={styles.buttonPrimary}>Open record</Link> : null}
          <button type="button" className={styles.buttonSecondary} onClick={() => void actions.updateRecommendationState(recommendation, 'snoozed')} disabled={actions.busyId === recommendation.id}>Snooze</button>
          <button type="button" className={styles.buttonSecondary} onClick={() => void actions.updateRecommendationState(recommendation, 'not_relevant')} disabled={actions.busyId === recommendation.id}>Dismiss</button>
        </div>
      </>
    );
  }

  if (item.kind === 'task') {
    const task = item.data;
    const draft = actions.taskDrafts[task.id] ?? {
      due_date: toDateTimeLocal(task.due_date),
      priority: task.priority,
      notes: task.notes ?? '',
    };
    return (
      <>
        <div className={styles.panelHeaderCompact}>
          <div>
            <div className={styles.panelEyebrow}>Task</div>
            <h2 className={styles.panelTitle}>{task.title}</h2>
            <p className={styles.panelDescription}>{buildTaskSupportLine(task)}</p>
          </div>
        </div>
        <div className={styles.formStack}>
          <div className={styles.fieldGroup}>
            <label className={styles.fieldLabel}>Due</label>
            <input
              className={styles.input}
              type="datetime-local"
              name={`task-due-${task.id}`}
              value={draft.due_date}
              onChange={(event) =>
                actions.setTaskDrafts((current) => ({
                  ...current,
                  [task.id]: {
                    due_date: event.target.value,
                    priority: current[task.id]?.priority ?? task.priority,
                    notes: current[task.id]?.notes ?? task.notes ?? '',
                  },
                }))
              }
            />
          </div>
          <div className={styles.fieldGroup}>
            <label className={styles.fieldLabel}>Priority</label>
            <select
              className={styles.select}
              name={`task-priority-${task.id}`}
              value={draft.priority}
              onChange={(event) =>
                actions.setTaskDrafts((current) => ({
                  ...current,
                  [task.id]: {
                    due_date: current[task.id]?.due_date ?? toDateTimeLocal(task.due_date),
                    priority: event.target.value as TaskItem['priority'],
                    notes: current[task.id]?.notes ?? task.notes ?? '',
                  },
                }))
              }
            >
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
            </select>
          </div>
          <div className={styles.fieldGroup}>
            <label className={styles.fieldLabel}>Notes</label>
            <textarea
              className={styles.textarea}
              name={`task-notes-${task.id}`}
              value={draft.notes}
              onChange={(event) =>
                actions.setTaskDrafts((current) => ({
                  ...current,
                  [task.id]: {
                    due_date: current[task.id]?.due_date ?? toDateTimeLocal(task.due_date),
                    priority: current[task.id]?.priority ?? task.priority,
                    notes: event.target.value,
                  },
                }))
              }
            />
          </div>
          <div className={styles.detailActions}>
            <Link href={taskPath(task)} className={styles.buttonSecondary}>Open record</Link>
            <button type="button" className={styles.buttonPrimary} onClick={() => void actions.saveTask(task)} disabled={actions.busyId === `task-save-${task.id}`}>Save changes</button>
            {task.status !== 'completed' ? (
              <button type="button" className={styles.buttonSecondary} onClick={() => void actions.completeTask(task.id)} disabled={actions.busyId === `task-${task.id}`}>Mark done</button>
            ) : null}
          </div>
        </div>
      </>
    );
  }

  if (item.kind === 'lead') {
    const lead = item.data;
    return (
      <>
        <div className={styles.panelHeaderCompact}>
          <div>
            <div className={styles.panelEyebrow}>Lead</div>
            <h2 className={styles.panelTitle}>{lead.name}</h2>
            <p className={styles.panelDescription}>{lead.next_best_action || lead.ai_summary || 'No next action logged yet.'}</p>
          </div>
        </div>
        <div className={styles.detailMetaStack}>
          {lead.email ? <div className={styles.metaLine}>Email: {lead.email}</div> : null}
          {lead.phone ? <div className={styles.metaLine}>Phone: {lead.phone}</div> : null}
          <div className={styles.metaLine}>Source: {lead.source}</div>
        </div>
        <div className={styles.detailActions}>
          <Link href={`/leads/${lead.id}`} className={styles.buttonPrimary}>Open inbox</Link>
        </div>
      </>
    );
  }

  if (item.kind === 'deal') {
    const deal = item.data;
    return (
      <>
        <div className={styles.panelHeaderCompact}>
          <div>
            <div className={styles.panelEyebrow}>Recovery</div>
            <h2 className={styles.panelTitle}>{deal.client_name || deal.title}</h2>
            <p className={styles.panelDescription}>{deal.next_action || 'No next action logged yet.'}</p>
          </div>
        </div>
        <div className={styles.detailMetaStack}>
                    <div className={styles.metaLine}>Deal value: {formatCurrency(deal.deal_value)}</div>
          <div className={styles.metaLine}>Stage: {sentenceCase(deal.stage)}</div>
        </div>
        <div className={styles.detailActions}>
          <Link href={dealPath(deal)} className={styles.buttonSecondary}>Open deal</Link>
          <button type="button" className={styles.buttonPrimary} onClick={() => void actions.createRecoveryTaskForDeal(deal)} disabled={actions.busyId === `deal-${deal.id}`}>Create Recovery Task</button>
        </div>
      </>
    );
  }

  if (item.kind === 'listing') {
    const listing = item.data;
    return (
      <>
        <div className={styles.panelHeaderCompact}>
          <div>
            <div className={styles.panelEyebrow}>Listing</div>
            <h2 className={styles.panelTitle}>{listing.address}</h2>
            <p className={styles.panelDescription}>{[listing.city, listing.neighborhood, listing.property_type].filter(Boolean).join(' • ')}</p>
          </div>
        </div>
        <div className={styles.detailMetaStack}>
                    <div className={styles.metaLine}>Price: {formatCurrency(listing.price)}</div>
          <div className={styles.metaLine}>{listing.beds} bd • {listing.baths} ba • {listing.sqft.toLocaleString()} sqft</div>
          <div className={styles.metaLine}>Status: {sentenceCase(listing.status)}</div>
        </div>
        <div className={styles.detailActions}>
          <Link href={`/listings/${listing.id}`} className={styles.buttonPrimary}>Open listing</Link>
        </div>
      </>
    );
  }

  if (item.kind === 'notification') {
    const notification = item.data;
    return (
      <>
        <div className={styles.panelHeaderCompact}>
          <div>
            <div className={styles.panelEyebrow}>Signal</div>
            <h2 className={styles.panelTitle}>{notification.title}</h2>
            <p className={styles.panelDescription}>{notification.message}</p>
          </div>
        </div>
        <div className={styles.detailMetaStack}>
          <div className={styles.metaLine}>Priority: {humanizePriority(notification.priority)}</div>
          <div className={styles.metaLine}>Created: {formatShortDateTime(notification.created_at)}</div>
        </div>
        <div className={styles.detailActions}>
        {notification.action_path ? <Link href={notification.action_path} className={styles.buttonPrimary}>Open record</Link> : null}
        </div>
      </>
    );
  }

  const watch = item.data;
  return (
    <>
      <div className={styles.panelHeaderCompact}>
        <div>
          <div className={styles.panelEyebrow}>Watch</div>
          <h2 className={styles.panelTitle}>{watch.name}</h2>
          <p className={styles.panelDescription}>{watch.result_count} listings • {watch.high_fit_count} high-fit matches</p>
        </div>
      </div>
      <div className={styles.detailMetaStack}>
        <div className={styles.metaLine}>Cache: {watch.cache_status ?? 'empty'}</div>
        <div className={styles.metaLine}>Status: {watch.watch_status ?? 'inactive'}</div>
      </div>
      <div className={styles.detailActions}>
        <Link href="/mls" className={styles.buttonPrimary}>Open MLS</Link>
        <button type="button" className={styles.buttonSecondary} onClick={() => void actions.refreshWatch(watch.id)} disabled={actions.busyId === `watch-${watch.id}`}>Refresh</button>
      </div>
    </>
  );
}

function emptyStateForQueue(queue: DashboardQueue) {
  if (queue === 'priorities') return 'No live recommendations right now.';
  if (queue === 'due_today') return 'No tasks are due today.';
  if (queue === 'hot_leads') return 'No hot leads are flagged right now.';
  if (queue === 'at_risk') return 'No deals need recovery right now.';
  if (queue === 'listings') return 'No featured listings are available right now.';
  return 'No active signals right now.';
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

function buildTaskSupportLine(task: TaskItem) {
  const parts = [sentenceCase(task.related_entity_type)];
  if (task.related_entity_id) {
    parts[0] = `${parts[0]} #${task.related_entity_id}`;
  }
  if (task.origin_title) {
    parts.push(task.origin_title);
  } else if (task.origin_type) {
    parts.push(sentenceCase(task.origin_type));
  }
  return parts.join(' • ');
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

function sentenceCase(value: string) {
  return value.replace(/_/g, ' ').replace(/\b\w/g, (match) => match.toUpperCase());
}

function humanizePriority(value: string) {
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function humanizeRecommendationTarget(recommendation: Recommendation) {
  return recommendation.related_entity_type ? sentenceCase(recommendation.related_entity_type) : 'General';
}

function formatDueLabel(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return 'Invalid due date';
  }
  return date.toLocaleString([], {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}

function formatShortDateTime(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return 'Invalid date';
  }
  return date.toLocaleString([], {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}
