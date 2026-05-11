'use client';

import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';

import GeneratedMessageCard from '@/components/ui/GeneratedMessageCard';
import InsightCard from '@/components/ui/InsightCard';
import LocationPreview from '@/components/ui/LocationPreview';
import RecommendationCard from '@/components/ui/RecommendationCard';
import ScoreBadge from '@/components/ui/ScoreBadge';
import TimelineItem from '@/components/ui/TimelineItem';
import ToastStack from '@/components/ui/ToastStack';
import WalkthroughCreatorPanel from '@/components/walkthrough/WalkthroughCreatorPanel';
import { useToastStack } from '@/hooks/useToastStack';
import { persistAssistantWorkflow } from '@/lib/assistantWorkflow';
import { fetchJson, sendJson, updateJson } from '@/lib/api';
import { formatCurrencyValue, formatDateTimeValue, formatNumberValue, useClientLocale } from '@/lib/locale';
import { recordRecentAction } from '@/components/system/systemMemory';
import type {
  GeneratedMessage,
  Insight,
  LeadSummary,
  ListingDetail,
  ListingRelationships,
  PipelineItem,
  Recommendation,
  RecommendationHistoryItem,
  TaskItem,
} from '@/types/dashboard';

import styles from './page.module.css';

function propertyTaskTitle(listing: ListingDetail, reason: string) {
  return `${reason} for ${listing.address}`;
}

function buildPropertyRecommendations(
  listing: ListingDetail,
  leads: LeadSummary[],
  tasks: TaskItem[],
  pipelineItems: PipelineItem[],
  insights: Insight[],
): Recommendation[] {
  const recommendations: Recommendation[] = [];

  if (!tasks.some((task) => task.status !== 'completed')) {
    recommendations.push({
      id: `listing-${listing.id}-task`,
      title: 'Create a marketing follow-up task',
      reason: 'This listing has no open execution task attached, so the next outreach or review step is easy to lose.',
      priority: 'high',
      related_entity_type: 'property',
      related_entity_id: listing.id,
      cta_label: 'Create task',
    });
  }

  if (leads.length > 0) {
    recommendations.push({
      id: `listing-${listing.id}-lead`,
      title: `Follow up with ${leads[0].name}`,
      reason: leads[0].next_best_action || 'A connected lead is active on this listing and should get the next touchpoint scheduled.',
      priority: leads[0].heat_score === 'hot' ? 'high' : 'medium',
      related_entity_type: 'lead',
      related_entity_id: leads[0].id,
      cta_label: 'Create follow-up',
    });
  }

  const opportunityInsight = insights.find((insight) => insight.severity === 'opportunity');
  if (opportunityInsight) {
    recommendations.push({
      id: `listing-${listing.id}-insight`,
      title: `Act on: ${opportunityInsight.title}`,
      reason: opportunityInsight.summary,
      priority: 'medium',
      related_entity_type: 'property',
      related_entity_id: listing.id,
      cta_label: 'Create review task',
    });
  }

  if (pipelineItems.some((item) => item.at_risk)) {
    recommendations.push({
      id: `listing-${listing.id}-deal`,
      title: 'Review at-risk deal on this listing',
      reason: 'A linked pipeline card is below the healthy probability range and needs a logged next action.',
      priority: 'high',
      related_entity_type: 'deal',
      related_entity_id: pipelineItems.find((item) => item.at_risk)?.id ?? null,
      cta_label: 'Create rescue task',
    });
  }

  return recommendations;
}

function workspaceStudioWorkflowFromListing(listing: ListingDetail) {
  return {
    type: 'workspace.studio' as const,
    listing_id: listing.id,
    address: listing.address,
    city: listing.city,
    neighborhood: listing.neighborhood,
    price: listing.price,
    property_type: listing.property_type,
    hoa_information: listing.hoa_information,
    tone: listing.tone,
    broker_notes: listing.notes || '',
    bedrooms: listing.beds,
    bathrooms: listing.baths,
    square_feet: listing.sqft,
    lot_size_sqft: listing.lot_size_sqft ?? undefined,
    draft: {
      headline: `${listing.address} | ${listing.city}`,
      mls_description: listing.mls_description || listing.description || '',
      zillow_description: listing.social_version || listing.mls_description || listing.description || '',
      redfin_description: listing.luxury_version || listing.mls_description || listing.description || '',
      social_version: listing.social_version || '',
      luxury_version: listing.luxury_version || '',
      features: listing.features,
      upgrades: listing.upgrades,
      neighborhood_highlights: listing.neighborhood_highlights,
      confidence_summary: 'Loaded from the current listing record. Review portal copy and property facts before publishing.',
      image_urls: listing.gallery_images,
      verification_checklist: [
        'Confirm price, status, and HOA information.',
        'Verify bedroom, bathroom, square footage, and lot size facts.',
        'Review Zillow, Redfin, and MLS language before publication.',
      ],
    },
  };
}

export default function ListingDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const locale = useClientLocale();
  const [listing, setListing] = useState<ListingDetail | null>(null);
  const [relationships, setRelationships] = useState<ListingRelationships | null>(null);
  const [insights, setInsights] = useState<Insight[]>([]);
  const [kitMessages, setKitMessages] = useState<GeneratedMessage[]>([]);
  const [recommendationHistory, setRecommendationHistory] = useState<RecommendationHistoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [kitLoading, setKitLoading] = useState(false);
  const [taskTitle, setTaskTitle] = useState('');
  const [taskNotes, setTaskNotes] = useState('');
  const [taskPriority, setTaskPriority] = useState<'low' | 'medium' | 'high'>('medium');
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();

  function listingRoute() {
    return `/listings/${params.id}`;
  }

  function openAssistant(prompt: string) {
    recordRecentAction({ label: 'Listing Assistant', description: prompt, route: listingRoute(), meta: 'Copilot' }, 'action');
    window.dispatchEvent(new CustomEvent('assistant:set-context', {
      detail: {
        open: true,
        prompt,
        context: listing
          ? { route: listingRoute(), entity_type: 'listing', entity_id: listing.id }
          : { route: listingRoute() },
      },
    }));
  }

  function startWorkspaceStudio() {
    if (!listing) return;
    recordRecentAction({ label: 'Send to Zillow Creator', description: listing.address, route: '/workspace/studio', meta: 'Studio' }, 'action');
    persistAssistantWorkflow(workspaceStudioWorkflowFromListing(listing));
    openAssistant(`Open the Zillow Creator for ${listing.address} and review the draft.`);
    router.push('/workspace/studio');
  }

  function startProposal() {
    if (!listing) return;
    recordRecentAction({ label: 'Build Proposal', description: listing.address, route: '/finance', meta: 'Finance' }, 'action');
    persistAssistantWorkflow({
      type: 'finance.mortgage',
      home_price: listing.price,
      down_payment: Math.max(Math.round(listing.price * 0.2), 0),
      annual_rate_percent: 6.625,
      term_years: 30,
      annual_taxes: 0,
      annual_insurance: 0,
      monthly_pmi: 0,
      monthly_hoa: 0,
      fixed30_rate: 6.625,
      arm5_rate: 5.875,
      arm7_rate: 6.05,
      arm10_rate: 6.2,
    });
    openAssistant(`Build a financing proposal for ${listing.address}.`);
    router.push('/finance');
  }

  function startMailDraft() {
    if (!listing) return;
    recordRecentAction({ label: 'Draft Listing Email', description: listing.address, route: '/mail', meta: 'Mail' }, 'action');
    persistAssistantWorkflow({
      type: 'mail.compose',
      to_email: '',
      subject: `Listing follow-up for ${listing.address}`,
      body: `Hi,\n\nI wanted to share the latest details for ${listing.address}. Let me know if you'd like a finance comparison, a fresh property summary, or a showing time.\n`,
    });
    openAssistant(`Draft an email for ${listing.address}.`);
    router.push('/mail');
  }

  async function loadListing(listingId: string) {
    const [detail, linked, listingInsights, recommendationHistoryData] = await Promise.all([
      fetchJson<ListingDetail>(`/listings/${listingId}`),
      fetchJson<ListingRelationships>(`/listings/${listingId}/relationships`),
      fetchJson<Insight[]>(`/listings/${listingId}/insights`),
      fetchJson<RecommendationHistoryItem[]>(`/recommendations/history?related_entity_type=property&related_entity_id=${listingId}`),
    ]);
    setListing(detail);
    setRelationships(linked);
    setInsights(listingInsights);
    setRecommendationHistory(recommendationHistoryData);
    setTaskTitle(`Review ${detail.address}`);
    setTaskNotes('Review listing activity, lead movement, and seller update needs.');
  }

  useEffect(() => {
    if (!params?.id) return;
    
    // Safety check: if ID is not numeric, it shouldn't be handled by this dynamic route
    // /listings/new is now handled by a static route sibling
    if (!/^\d+$/.test(params.id)) {
      if (params.id === 'new') {
        // This case should be handled by the static route, but as a fallback:
        router.replace('/listings/new');
      } else {
        setError(`Invalid listing ID: ${params.id}`);
        setLoading(false);
      }
      return;
    }

    setLoading(true);
    loadListing(params.id)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, [params?.id, router]);

  const propertyRecommendations = useMemo(() => {
    if (!listing || !relationships) return [];
    return buildPropertyRecommendations(
      listing,
      relationships.leads,
      relationships.tasks,
      relationships.pipeline_items,
      insights,
    );
  }, [insights, listing, relationships]);

  async function createTask(
    title: string,
    notes: string,
    priority: 'low' | 'medium' | 'high' = 'medium',
    recommendation?: Recommendation,
  ) {
    if (!listing) return;
    setActionLoading(title);
    try {
      await sendJson<TaskItem>('/tasks', {
        title,
        due_date: new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
        priority,
        status: 'open',
        review_state: 'new',
        related_entity_type: 'listing',
        related_entity_id: listing.id,
        origin_type: recommendation ? 'recommendation' : 'manual',
        origin_id: recommendation?.id ?? null,
        origin_title: recommendation?.title ?? null,
        origin_action_path: recommendation?.action_path ?? `/listings/${listing.id}`,
        notes,
      });
      await loadListing(String(listing.id));
      notifySuccess(recommendation ? `Task created from recommendation: ${title}` : `Task created: ${title}`);
    } catch (taskError) {
      notifyError(taskError instanceof Error ? taskError.message : 'Task creation failed.');
    } finally {
      setActionLoading(null);
    }
  }

  async function markRecommendation(recommendation: Recommendation, status: 'done' | 'snoozed' | 'not_relevant') {
    setActionLoading(recommendation.id);
    try {
      await updateJson(`/recommendations/${recommendation.id}/state`, {
        status,
        snooze_hours: status === 'snoozed' ? 4 : undefined,
        title: recommendation.title,
        reason: recommendation.reason,
        related_entity_type: recommendation.related_entity_type,
        related_entity_id: recommendation.related_entity_id,
        action_path: recommendation.action_path,
      });
      await loadListing(String(listing?.id ?? params.id));
      notifySuccess(`Recommendation ${status === 'done' ? 'completed' : status === 'snoozed' ? 'snoozed' : 'hidden'} for this listing.`);
    } catch (recommendationError) {
      notifyError(recommendationError instanceof Error ? recommendationError.message : 'Unable to update recommendation.');
    } finally {
      setActionLoading(null);
    }
  }

  async function generateKit() {
    if (!listing) return;
    setKitLoading(true);
    try {
      const messages = await fetchJson<GeneratedMessage[]>(`/listings/${listing.id}/generate-kit`, { method: 'POST' });
      setKitMessages(messages);
      notifySuccess('Listing kit generated.');
    } catch (kitError) {
      notifyError(kitError instanceof Error ? kitError.message : 'Unable to generate listing kit.');
    } finally {
      setKitLoading(false);
    }
  }

  async function copyMessage(body: string) {
    if (!navigator?.clipboard) {
      notifyError('Clipboard access is unavailable in this browser.');
      return;
    }
    await navigator.clipboard.writeText(body);
    notifySuccess('Copied generated copy to clipboard.');
  }

  if (error) {
    return <main className={styles.state}>Listing unavailable: {error}</main>;
  }

  if (loading || !listing || !relationships) {
    return <main className={styles.state}>Loading property workspace...</main>;
  }

  const gallery = (listing.gallery_images.length > 0 ? listing.gallery_images : [listing.image]).filter(Boolean);

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
      <section className={styles.hero}>
        <div>
          <div className={styles.eyebrow}>Property workspace</div>
          <h1 className={styles.title}>{listing.address}</h1>
          <p className={styles.subtitle}>
            {formatCurrencyValue(listing.price, locale)} | {listing.neighborhood}, {listing.city} | {listing.beds} bd | {listing.baths} ba | {formatNumberValue(listing.sqft, locale)} sqft
          </p>
          <div className={styles.actionRow}>
            <Link href="/workspace" className={styles.secondaryAction}>Back to Workspace</Link>
            <button type="button" className={styles.secondaryAction} onClick={startWorkspaceStudio}>
              Send to Zillow Creator
            </button>
            <button type="button" className={styles.secondaryAction} onClick={() => openAssistant(`Review the property workspace for ${listing.address}.`)}>
              Open in Assistant
            </button>
            <button type="button" className={styles.secondaryAction} onClick={startProposal}>
              Build Proposal
            </button>
            <button type="button" className={styles.secondaryAction} onClick={startMailDraft}>
              Draft Email
            </button>
            <button
              type="button"
              className={styles.primaryAction}
              onClick={() => createTask(propertyTaskTitle(listing, 'Review listing activity'), 'Review showings, lead activity, and next seller update.', 'high')}
              disabled={actionLoading !== null}
            >
              Create review task
            </button>
            <button type="button" className={styles.secondaryAction} onClick={generateKit} disabled={kitLoading}>
              {kitLoading ? 'Generating kit...' : 'Generate listing kit'}
            </button>
          </div>
        </div>

        <div className={styles.heroMeta}>
          <div className={styles.statGrid}>
            <div className={styles.statCard}>
              <div className={styles.statLabel}>Status</div>
              <div className={styles.statValue}>{listing.status}</div>
            </div>
            <div className={styles.statCard}>
              <div className={styles.statLabel}>Monthly Views</div>
              <div className={styles.statValue}>{listing.views}</div>
            </div>
            <div className={styles.statCard}>
              <div className={styles.statLabel}>Linked Leads</div>
              <div className={styles.statValue}>{relationships.leads.length}</div>
            </div>
            <div className={styles.statCard}>
              <div className={styles.statLabel}>Linked Deals</div>
              <div className={styles.statValue}>{relationships.pipeline_items.length}</div>
            </div>
          </div>
          <div className={styles.tagRow}>
            {listing.tags.map((tag) => (
              <span key={tag} className={styles.tag}>{tag}</span>
            ))}
          </div>
        </div>
      </section>

      <section className={styles.commandDeck}>
        <article className={styles.commandCard}>
          <div className={styles.commandLabel}>Workspace</div>
          <div className={styles.commandTitle}>Stage this property in the Zillow Creator.</div>
          <div className={styles.commandBody}>Prefills the AI listing studio with property facts, notes, and portal copy.</div>
          <button type="button" className={styles.secondaryAction} onClick={startWorkspaceStudio}>Send to Zillow Creator</button>
        </article>
        <article className={styles.commandCard}>
          <div className={styles.commandLabel}>Finance</div>
          <div className={styles.commandTitle}>Build a financing comparison for this listing.</div>
          <div className={styles.commandBody}>Moves the purchase scenario into Finance with mortgage comparison defaults.</div>
          <button type="button" className={styles.secondaryAction} onClick={startProposal}>Build Proposal</button>
        </article>
        <article className={styles.commandCard}>
          <div className={styles.commandLabel}>Assistant</div>
          <div className={styles.commandTitle}>Open a route-aware brief for this listing.</div>
          <div className={styles.commandBody}>Starts the copilot with this listing as the current context.</div>
          <button type="button" className={styles.secondaryAction} onClick={() => openAssistant(`Draft listing copy and a client-ready summary for ${listing.address}.`)}>
            Open in Assistant
          </button>
        </article>
      </section>

      <WalkthroughCreatorPanel
        listingId={listing.id}
        propertyAddress={listing.address}
        title="3D listing walkthrough"
      />

      <section className={styles.grid}>
        <section className={styles.section}>
          <div className={styles.sectionHeader}>
            <h2>Visuals</h2>
            <span>{gallery.length} assets</span>
          </div>
          <div className={styles.media}>
            <div
              className={styles.primaryImage}
              style={gallery[0] ? { backgroundImage: `linear-gradient(180deg, rgba(255,255,255,0.08), transparent 30%), url(${gallery[0]})` } : undefined}
            />
            <div className={styles.gallery}>
              {gallery.slice(1).map((image, index) => (
                <div
                  key={`${image}-${index}`}
                  className={styles.galleryTile}
                  style={{ backgroundImage: `linear-gradient(180deg, rgba(255,255,255,0.08), transparent 30%), url(${image})` }}
                />
              ))}
            </div>
          </div>
        </section>

        <div className={styles.sideStack}>
          <section className={styles.panel}>
            <div className={styles.sectionHeader}>
              <h2>Location</h2>
              <span>{listing.property_type}</span>
            </div>
            <LocationPreview address={listing.address} title="Listing map" height={208} />
          </section>

          <section className={styles.panel}>
            <div className={styles.sectionHeader}>
              <h2>Execution Queue</h2>
              <span>{propertyRecommendations.length} actions</span>
            </div>
            <div className={styles.cardList}>
              {propertyRecommendations.map((recommendation) => (
              <RecommendationCard
                key={recommendation.id}
                recommendation={recommendation}
                actionLabel="Create task"
                disabled={actionLoading !== null}
                  onAction={() =>
                    createTask(
                      recommendation.title,
                      recommendation.reason,
                      recommendation.priority === 'high' ? 'high' : 'medium',
                      recommendation,
                    )
                  }
                  secondaryActionLabel="Snooze"
                  onSecondaryAction={() => markRecommendation(recommendation, 'snoozed')}
                  tertiaryActionLabel="Done"
                  onTertiaryAction={() => markRecommendation(recommendation, 'done')}
                />
              ))}
            </div>
          </section>
        </div>
      </section>

      <section className={styles.grid}>
        <section className={styles.section}>
          <div className={styles.sectionHeader}>
            <h2>Smart Property Insights</h2>
            <span>{insights.length} signals</span>
          </div>
          <div className={styles.insightGrid}>
            {insights.map((insight) => (
              <InsightCard key={insight.id} insight={insight} />
            ))}
          </div>
        </section>

        <section className={styles.panel}>
          <div className={styles.sectionHeader}>
            <h2>Listing Notes</h2>
            <span>{listing.hoa_information || 'No HOA details'}</span>
          </div>
          <div className={styles.copyBlock}>
            <p className={styles.copyText}>{listing.notes || listing.description || 'No internal notes recorded yet.'}</p>
            <div className={styles.infoGrid}>
              <div className={styles.infoCard}>
                <span>MLS copy</span>
                <strong>{listing.mls_description || 'Generate listing kit to create MLS copy.'}</strong>
              </div>
              <div className={styles.infoCard}>
                <span>Lot size</span>
                <strong>{listing.lot_size_sqft ? `${formatNumberValue(listing.lot_size_sqft, locale)} sqft` : 'Verify lot size'}</strong>
              </div>
              <div className={styles.infoCard}>
                <span>Upgrades</span>
                <strong>{listing.upgrades.join(', ') || 'No upgrades logged yet.'}</strong>
              </div>
              <div className={styles.infoCard}>
                <span>Highlights</span>
                <strong>{listing.neighborhood_highlights.join(', ') || 'No highlights logged yet.'}</strong>
              </div>
            </div>
          </div>
        </section>
      </section>

      <section className={styles.grid}>
        <section className={styles.section}>
          <div className={styles.sectionHeader}>
            <h2>Asset Vault</h2>
            <span>{listing.generated_assets.length + kitMessages.length} total outputs</span>
          </div>
          <div className={styles.cardList}>
            {listing.generated_assets.length ? listing.generated_assets.map((message) => (
              <GeneratedMessageCard key={`stored-${message.id}`} message={message} onAction={() => copyMessage(message.body)} />
            )) : (
              <div className={styles.emptyState}>This listing does not have stored assets yet. Generate a kit to save MLS, flyer, and social copy here.</div>
            )}
            {kitMessages.length > 0 ? kitMessages.map((message) => (
              <GeneratedMessageCard key={message.id} message={message} onAction={() => copyMessage(message.body)} />
            )) : null}
          </div>
        </section>

        <section className={styles.panel}>
          <div className={styles.sectionHeader}>
            <h2>Quick Task</h2>
            <span>Listing workflow</span>
          </div>
          <div className={styles.cardList}>
            <input
              className={styles.taskInput}
              value={taskTitle}
              onChange={(event) => setTaskTitle(event.target.value)}
              placeholder="Task title"
            />
            <textarea
              className={styles.taskTextarea}
              value={taskNotes}
              onChange={(event) => setTaskNotes(event.target.value)}
              placeholder="Task notes"
            />
            <div className={styles.actionRow}>
              <select className={styles.taskSelect} value={taskPriority} onChange={(event) => setTaskPriority(event.target.value as 'low' | 'medium' | 'high')}>
                <option value="low">low priority</option>
                <option value="medium">medium priority</option>
                <option value="high">high priority</option>
              </select>
              <button
                type="button"
                className={styles.primaryAction}
                onClick={() => createTask(taskTitle, taskNotes, taskPriority)}
                disabled={actionLoading !== null || !taskTitle.trim()}
              >
                Add Task
              </button>
            </div>
          </div>
        </section>
      </section>

      <section className={styles.grid}>
        <section className={styles.panel}>
          <div className={styles.sectionHeader}>
            <h2>Recommendation History</h2>
            <span>{recommendationHistory.length} recorded</span>
          </div>
          <div className={styles.cardList}>
            {recommendationHistory.length ? recommendationHistory.map((item) => (
              <div key={item.id} className={styles.infoCard}>
                <span>{item.last_action || item.status || 'open'}</span>
                <strong>{item.title || item.id}</strong>
                <div className={styles.copyText}>{item.reason || 'No explanation stored.'}</div>
                <div className={styles.linkMeta}>
                  {item.updated_at ? formatDateTimeValue(item.updated_at, locale, { dateStyle: 'medium', timeStyle: 'short' }) : 'No timestamp'}
                  {item.suppressed_until ? ` | suppressed until ${formatDateTimeValue(item.suppressed_until, locale, { dateStyle: 'medium', timeStyle: 'short' })}` : ''}
                </div>
                {item.resolved_task_title ? (
                  <div className={styles.linkMeta}>
                    Resolved with{' '}
                    <Link href={item.resolution_path || '/tasks'} className={styles.historyLink}>
                      {item.resolved_task_title}
                    </Link>
                  </div>
                ) : null}
                {!item.resolved_task_title && item.action_path ? (
                  <div className={styles.linkMeta}>
                    Resolution path:{' '}
                    <Link href={item.action_path} className={styles.historyLink}>
                      Open record
                    </Link>
                  </div>
                ) : null}
              </div>
            )) : <div className={styles.emptyState}>Completed or snoozed listing recommendations will show up here.</div>}
          </div>
        </section>

        <section className={styles.panel}>
          <div className={styles.sectionHeader}>
            <h2>Related Activity</h2>
            <span>{relationships.tasks.length} tasks</span>
          </div>
          <div className={styles.cardList}>
            {relationships.leads.map((lead) => (
              <Link key={lead.id} href={`/leads/${lead.id}`} className={styles.linkCard}>
                <div className={styles.linkHeader}>
                  <strong>{lead.name}</strong>
                  <ScoreBadge value={lead.heat_score} variant={lead.heat_score} />
                </div>
                <div className={styles.linkMeta}>{lead.next_best_action || lead.property_address || 'Lead linked to this listing.'}</div>
              </Link>
            ))}
            {relationships.pipeline_items.map((item) => (
              <div key={item.id} className={styles.linkCard}>
                <div className={styles.linkHeader}>
                  <strong>{item.title}</strong>
                  <ScoreBadge value={item.confidence_label ?? 'watch'} variant={item.at_risk ? 'high' : 'medium'} />
                </div>
                <div className={styles.linkMeta}>
                  {item.next_action || 'No next action recorded.'} | {formatCurrencyValue(item.deal_value, locale)}
                </div>
              </div>
            ))}
            {relationships.tasks.map((task) => (
              <TimelineItem
                key={task.id}
                title={task.title}
                description={task.notes || `${task.priority} priority ${task.related_entity_type} task`}
                meta={formatDateTimeValue(task.due_date, locale, { dateStyle: 'medium', timeStyle: 'short' }) || task.due_date}
              />
            ))}
          </div>
        </section>
      </section>
    </main>
  );
}
