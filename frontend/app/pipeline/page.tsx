'use client';

import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { useEffect, useMemo, useState } from 'react';

import RecommendationCard from '@/components/ui/RecommendationCard';
import ScoreBadge from '@/components/ui/ScoreBadge';
import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { fetchJson, sendJson, updateJson } from '@/lib/api';
import { formatCurrencyValue, getClientLocale } from '@/lib/locale';
import type { PipelineItem, PipelineStage, Recommendation } from '@/types/dashboard';

import styles from './page.module.css';

const stages: PipelineStage[] = ['lead', 'showing', 'offer', 'pending', 'closed'];
type PipelineTemplate = { title: string; notes: string; priority: 'low' | 'medium' | 'high' };

function formatCurrency(value: unknown) {
  return formatCurrencyValue(value, getClientLocale());
}

export default function PipelinePage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [items, setItems] = useState<PipelineItem[]>([]);
  const [priorities, setPriorities] = useState<Recommendation[]>([]);
  const [nextActionDrafts, setNextActionDrafts] = useState<Record<number, string>>({});
  const [busyId, setBusyId] = useState<number | null>(null);
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();

  async function load() {
    const [data, proactive] = await Promise.all([
      fetchJson<PipelineItem[]>('/pipeline'),
      fetchJson<Recommendation[]>('/proactive/recommendations?surface=pipeline&limit=4'),
    ]);
    setItems(data);
    setPriorities(proactive);
    setNextActionDrafts(Object.fromEntries(data.map((item) => [item.id, item.next_action ?? ''])));
  }

  useEffect(() => {
    load().catch((error: Error) => notifyError(error.message));
  }, []);

  const focusedItemId = Number(searchParams.get('item') || '');

  useEffect(() => {
    if (!focusedItemId) return;
    const element = document.getElementById(`pipeline-item-${focusedItemId}`);
    element?.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }, [focusedItemId, items.length]);

  async function move(item: PipelineItem, stage: PipelineStage) {
    setBusyId(item.id);
    try {
      await updateJson(`/pipeline/${item.id}`, { stage });
      await load();
      notifySuccess(`Moved ${item.client_name || item.title} to ${stage}.`);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to update pipeline stage.');
    } finally {
      setBusyId(null);
    }
  }

  async function saveNextAction(item: PipelineItem) {
    setBusyId(item.id);
    try {
      await updateJson(`/pipeline/${item.id}`, { next_action: nextActionDrafts[item.id] ?? '' });
      await load();
      notifySuccess(`Updated next action for ${item.client_name || item.title}.`);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to save next action.');
    } finally {
      setBusyId(null);
    }
  }

  async function createRecoveryTask(item: PipelineItem, recommendationId?: string) {
    setBusyId(item.id);
    try {
      await sendJson<{ id: number; title: string }>('/tasks', {
        title: `Recover ${item.client_name || item.title}`,
        due_date: new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
        priority: item.at_risk ? 'high' : 'medium',
        status: 'open',
        review_state: 'new',
        related_entity_type: item.lead_id ? 'lead' : item.listing_id ? 'listing' : 'pipeline',
        related_entity_id: item.lead_id ?? item.listing_id ?? item.id,
        origin_type: recommendationId ? 'recommendation' : 'pipeline',
        origin_id: recommendationId ?? null,
        origin_title: recommendationId ? item.recommendations?.find((entry) => entry.id === recommendationId)?.title ?? null : `Recover ${item.client_name || item.title}`,
        origin_action_path: pipelineItemPath(item),
        notes: buildPipelineTaskContext(item, item.next_action || `Review ${item.title} and move the deal forward.`),
      });
      await load();
      notifySuccess(`Created recovery task for ${item.client_name || item.title}.`);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to create recovery task.');
    } finally {
      setBusyId(null);
    }
  }

  async function createTemplateTask(item: PipelineItem, template: PipelineTemplate) {
    setBusyId(item.id);
    try {
      await sendJson('/tasks', {
        title: template.title,
        due_date: new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
        priority: template.priority,
        status: 'open',
        review_state: 'new',
        related_entity_type: item.lead_id ? 'lead' : item.listing_id ? 'listing' : 'pipeline',
        related_entity_id: item.lead_id ?? item.listing_id ?? item.id,
        origin_type: 'template',
        origin_title: template.title,
        origin_action_path: pipelineItemPath(item),
        notes: buildPipelineTaskContext(item, template.notes),
      });
      await load();
      notifySuccess(`Created template task for ${item.client_name || item.title}.`);
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to create template task.');
    } finally {
      setBusyId(null);
    }
  }

  function itemPath(item: PipelineItem) {
    if (item.lead_id) {
      return `/leads/${item.lead_id}`;
    }
    if (item.listing_id) {
      return `/listings/${item.listing_id}`;
    }
    return '/pipeline';
  }

  function pipelineItemPath(item: PipelineItem) {
    return `/pipeline?item=${item.id}`;
  }

  const sortedItems = useMemo(() => [...items].sort((a, b) => (a.probability ?? 0) - (b.probability ?? 0)), [items]);

  async function updateRecommendationState(recommendation: Recommendation, status: 'snoozed' | 'not_relevant') {
    try {
      await updateJson(`/recommendations/${recommendation.id}/state`, {
        status,
        snooze_hours: status === 'snoozed' ? 6 : undefined,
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
      await load();
      notifySuccess(status === 'snoozed' ? 'Priority snoozed.' : 'Priority dismissed.');
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to update recommendation.');
    }
  }

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
      <section className={styles.hero}>
        <div className={styles.eyebrow}>Deal Pipeline</div>
        <h1 className={styles.title}>See every active deal by stage, value, confidence, and next action.</h1>
        <p className={styles.subtitle}>The pipeline is deal-centric, not just inventory-centric, so agents can spot risk and move work forward faster.</p>
      </section>

      {priorities.length ? (
        <section className={styles.board}>
          <div className={styles.columns}>
            {priorities.slice(0, 3).map((recommendation) => (
              <div key={recommendation.id} className={styles.column}>
                <RecommendationCard
                  recommendation={recommendation}
                  actionLabel={recommendation.cta_label || 'Open'}
                  actionHref={recommendation.action_path || undefined}
                  secondaryActionLabel="Snooze"
                  onSecondaryAction={() => updateRecommendationState(recommendation, 'snoozed')}
                  tertiaryActionLabel="Dismiss"
                  onTertiaryAction={() => updateRecommendationState(recommendation, 'not_relevant')}
                />
              </div>
            ))}
          </div>
        </section>
      ) : null}

      <section className={styles.board}>
        <div className={styles.columns}>
          {stages.map((stage) => (
            <div key={stage} className={styles.column}>
              <div className={styles.columnHeader}>
                <div className={styles.columnTitle}>{stage}</div>
                <span className={styles.columnCount}>{sortedItems.filter((item) => item.stage === stage).length}</span>
              </div>
              <div className={styles.columnBody}>
                {sortedItems.filter((item) => item.stage === stage).length ? (
                  sortedItems.filter((item) => item.stage === stage).map((item) => (
                    <article key={item.id} id={`pipeline-item-${item.id}`} className={`${styles.card} ${focusedItemId === item.id ? styles.cardFocused : ''}`}>
                      <div className={styles.cardHeader}>
                        <div>
                          <div className={styles.cardTitle}>{item.client_name || item.title}</div>
                          <div className={styles.meta}>{item.title}</div>
                        </div>
                      </div>
                      <div className={styles.valueRow}>
                        <strong className={styles.cardValue}>{formatCurrency(item.deal_value)}</strong>
                        <span className={styles.meta}>Days in stage: {item.days_in_stage}</span>
                      </div>
                      <div className={styles.badgeRow}>
                        <ScoreBadge
                          value={`${Math.round((item.probability ?? 0) * 100)}%`}
                          variant={item.at_risk ? 'low' : (item.probability ?? 0) >= 0.8 ? 'high' : 'medium'}
                          label={item.confidence_label ?? 'probability'}
                        />
                      </div>
                      <textarea
                        className={styles.textarea}
                        value={nextActionDrafts[item.id] ?? ''}
                        onChange={(event) => setNextActionDrafts((current) => ({ ...current, [item.id]: event.target.value }))}
                        placeholder="Log the next action needed to move this deal."
                      />
                      <div className={styles.cardActions}>
                        <button type="button" className={styles.secondaryButton} onClick={() => saveNextAction(item)} disabled={busyId === item.id}>
                          Save
                        </button>
                        <button type="button" className={styles.primaryButton} onClick={() => createRecoveryTask(item)} disabled={busyId === item.id}>
                          {item.at_risk ? 'Recovery Task' : 'Create Task'}
                        </button>
                        <Link href={itemPath(item)} className={styles.linkButton}>
                          Open
                        </Link>
                      </div>
                      <div className={styles.templateActions}>
                        {getPipelineTemplates(item).map((template) => (
                          <button
                            key={template.title}
                            type="button"
                            className={styles.linkButton}
                            onClick={() => createTemplateTask(item, template)}
                            disabled={busyId === item.id}
                          >
                            {template.title}
                          </button>
                        ))}
                      </div>
                      {item.recommendations?.[0] ? (
                        <div className={styles.recommendationWrap}>
                          <RecommendationCard
                            recommendation={item.recommendations[0]}
                            actionLabel="Create Task"
                            onAction={() => createRecoveryTask(item, item.recommendations?.[0]?.id)}
                            secondaryActionLabel="Open Deal"
                            onSecondaryAction={() => router.push(pipelineItemPath(item))}
                            disabled={busyId === item.id}
                          />
                        </div>
                      ) : null}
                      <select className={styles.select} value={item.stage} onChange={(event) => move(item, event.target.value as PipelineStage)} disabled={busyId === item.id}>
                        {stages.map((value) => (
                          <option key={value} value={value}>{value}</option>
                        ))}
                      </select>
                    </article>
                  ))
                ) : (
                  <div className={styles.emptyColumn}>No deals in this stage.</div>
                )}
              </div>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}

function getPipelineTemplates(item: PipelineItem): PipelineTemplate[] {
  if (item.stage === 'lead') {
    return [
      { title: 'Qualify buyer intent', notes: 'Confirm financing, timeline, and decision makers before moving to showing.', priority: 'medium' },
      { title: 'Schedule discovery call', notes: 'Lock the next call and confirm property priorities.', priority: 'medium' },
    ];
  }
  if (item.stage === 'showing') {
    return [
      { title: 'Collect showing feedback', notes: 'Capture buyer objections, favorites, and urgency after the showing.', priority: 'high' },
      { title: 'Line up next tour', notes: 'Keep momentum by scheduling the next strongest match.', priority: 'medium' },
    ];
  }
  if (item.stage === 'offer') {
    return [
      { title: 'Review offer package', notes: 'Check contingencies, lender position, and negotiation strategy.', priority: 'high' },
      { title: 'Follow up on seller response', notes: 'Get status on the submitted offer and define the next move.', priority: 'high' },
    ];
  }
  if (item.stage === 'pending') {
    return [
      { title: 'Check financing milestone', notes: 'Confirm lender progress and whether contingencies remain on track.', priority: 'high' },
      { title: 'Confirm closing checklist', notes: 'Review inspections, escrow, and required signatures before close.', priority: 'medium' },
    ];
  }
  return [
    { title: 'Request testimonial', notes: 'Capture review and referral opportunity after closing.', priority: 'low' },
  ];
}

function buildPipelineTaskContext(item: PipelineItem, notes: string) {
  const context = [
    `Deal: ${item.title}`,
    item.client_name ? `Client: ${item.client_name}` : null,
    `Stage: ${item.stage}`,
    item.next_action ? `Current next action: ${item.next_action}` : null,
    item.at_risk ? 'Risk: flagged at risk in the pipeline.' : null,
    notes,
  ].filter(Boolean);
  return context.join('\n');
}
