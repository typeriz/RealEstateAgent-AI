'use client';

import { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import GeneratedMessageCard from '@/components/ui/GeneratedMessageCard';
import NotificationItem from '@/components/ui/NotificationItem';
import RecommendationCard from '@/components/ui/RecommendationCard';
import ScoreBadge from '@/components/ui/ScoreBadge';
import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { fetchJson, sendJson, updateJson } from '@/lib/api';
import { consumeAssistantWorkflow } from '@/lib/assistantWorkflow';
import type {
  DashboardStats,
  GeneratedMessage,
  HistoryEntry,
  LeadSummary,
  ListingCard,
  ListingDetail,
  ListingStatus,
  ListingStudioDraft,
  ListingStudioImagePayload,
  Notification,
  Opportunity,
  RecommendationHistoryItem,
  SavedView,
  TaskItem,
} from '@/types/dashboard';
import PropertyCard from '@/components/ui/PropertyCard';
import styles from './page.module.css';

const currency = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 });

type FilterKey = 'all' | ListingStatus;
type HistoryFilterKey = 'all' | 'listing' | 'lead' | 'investment';

async function fileToPayload(file: File): Promise<ListingStudioImagePayload> {
  const data_url = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error(`Failed to read ${file.name}`));
    reader.readAsDataURL(file);
  });

  return {
    filename: file.name,
    content_type: file.type || 'image/jpeg',
    data_url,
  };
}

export default function WorkspacePage() {
  const router = useRouter();
  const [listings, setListings] = useState<ListingCard[]>([]);
  const [leads, setLeads] = useState<LeadSummary[]>([]);
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [opportunities, setOpportunities] = useState<Opportunity[]>([]);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [search, setSearch] = useState('');
  const [historySearch, setHistorySearch] = useState('');
  const [historyFilter, setHistoryFilter] = useState<HistoryFilterKey>('all');
  const [filter, setFilter] = useState<FilterKey>('all');
  const [cityFilter, setCityFilter] = useState('');
  const [minBeds, setMinBeds] = useState('');
  const [minBaths, setMinBaths] = useState('');
  const [minPrice, setMinPrice] = useState('');
  const [fatalError, setFatalError] = useState<string | null>(null);
  const [studioLoading, setStudioLoading] = useState(false);
  const [studioSaving, setStudioSaving] = useState(false);
  const [studioDraft, setStudioDraft] = useState<ListingStudioDraft | null>(null);
  const [studioForm, setStudioForm] = useState({
    address: '',
    city: 'Los Angeles',
    neighborhood: '',
    price: '1250000',
    property_type: 'Single-family home',
    hoa_information: 'No HOA',
    tone: 'modern, confident, warm',
    broker_notes: '',
    bedrooms: '',
    bathrooms: '',
    square_feet: '',
    lot_size_sqft: '',
  });
  const [studioFiles, setStudioFiles] = useState<File[]>([]);
  const [assistantListingId, setAssistantListingId] = useState<number | null>(null);
  const [selectedListingDetail, setSelectedListingDetail] = useState<ListingDetail | null>(null);
  const [notificationBusyId, setNotificationBusyId] = useState<string | null>(null);
  const [opportunityBusyId, setOpportunityBusyId] = useState<string | null>(null);
  const [recommendationBusyId, setRecommendationBusyId] = useState<string | null>(null);
  const [watchBusyId, setWatchBusyId] = useState<string | null>(null);
  const [savedViews, setSavedViews] = useState<SavedView[]>([]);
  const [savedViewName, setSavedViewName] = useState('');
  const [recommendationHistory, setRecommendationHistory] = useState<RecommendationHistoryItem[]>([]);
  const [taskDrafts, setTaskDrafts] = useState<Record<number, { due_date: string; priority: TaskItem['priority'] }>>({});
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();

  function applyStudioWorkflow(workflow: ReturnType<typeof consumeAssistantWorkflow>) {
    if (!workflow || workflow.type !== 'workspace.studio') {
      return;
    }
    if (workflow.listing_id) {
      setAssistantListingId(workflow.listing_id);
    }
    setStudioForm((current) => ({
      ...current,
      address: workflow.address ?? current.address,
      city: workflow.city ?? current.city,
      neighborhood: workflow.neighborhood ?? current.neighborhood,
      price: workflow.price != null ? String(workflow.price) : current.price,
      property_type: workflow.property_type ?? current.property_type,
      hoa_information: workflow.hoa_information ?? current.hoa_information,
      tone: workflow.tone ?? current.tone,
      broker_notes: workflow.broker_notes ?? current.broker_notes,
      bedrooms: workflow.bedrooms != null ? String(workflow.bedrooms) : current.bedrooms,
      bathrooms: workflow.bathrooms != null ? String(workflow.bathrooms) : current.bathrooms,
      square_feet: workflow.square_feet != null ? String(workflow.square_feet) : current.square_feet,
      lot_size_sqft: workflow.lot_size_sqft != null ? String(workflow.lot_size_sqft) : current.lot_size_sqft,
    }));
    if (workflow.draft) {
      setStudioDraft({
        headline: workflow.draft.headline ?? 'Workspace draft',
        mls_description: workflow.draft.mls_description ?? '',
        zillow_description: workflow.draft.zillow_description ?? workflow.draft.mls_description ?? '',
        redfin_description: workflow.draft.redfin_description ?? workflow.draft.mls_description ?? '',
        social_version: workflow.draft.social_version ?? workflow.draft.zillow_description ?? '',
        luxury_version: workflow.draft.luxury_version ?? workflow.draft.redfin_description ?? '',
        compliance_notes: [],
        verification_checklist: workflow.draft.verification_checklist ?? [],
        image_urls: workflow.draft.image_urls ?? [],
        facts: {
          bedrooms: workflow.bedrooms ?? null,
          bathrooms: workflow.bathrooms ?? null,
          square_feet: workflow.square_feet ?? null,
          lot_size_sqft: workflow.lot_size_sqft ?? null,
          property_type: workflow.property_type ?? studioForm.property_type,
          features: workflow.draft.features ?? [],
          upgrades: workflow.draft.upgrades ?? [],
          neighborhood_highlights: workflow.draft.neighborhood_highlights ?? [],
          confidence_summary: workflow.draft.confidence_summary ?? 'Assistant-prepared draft loaded into the workspace.',
        },
      });
    }
  }

  function historyEndpoint(kindValue = historyFilter, searchValue = historySearch) {
    const params = new URLSearchParams({ limit: '12' });
    if (kindValue !== 'all') {
      params.set('kind', kindValue);
    }
    if (searchValue.trim()) {
      params.set('search', searchValue.trim());
    }
    return `/history/recent?${params.toString()}`;
  }

  function loadHistoryEntries(kindValue = historyFilter, searchValue = historySearch) {
    return fetchJson<HistoryEntry[]>(historyEndpoint(kindValue, searchValue))
      .then(setHistory)
      .catch((err: Error) => notifyError(err.message));
  }

  function loadWorkspace(options?: { fatal?: boolean }) {
    return Promise.all([
      fetchJson<ListingCard[]>('/listings'),
      fetchJson<LeadSummary[]>('/leads'),
      fetchJson<HistoryEntry[]>(historyEndpoint()),
      fetchJson<DashboardStats>('/dashboard/stats'),
      fetchJson<Opportunity[]>('/listings/feed/opportunities'),
      fetchJson<Notification[]>('/notifications'),
      fetchJson<SavedView[]>('/workspace/views'),
      fetchJson<RecommendationHistoryItem[]>('/recommendations/history'),
    ])
      .then(([listingData, leadData, historyData, dashboardData, opportunityData, notificationData, savedViewData, recommendationHistoryData]) => {
        setFatalError(null);
        setListings(listingData);
        setLeads(leadData);
        setHistory(historyData);
        setStats(dashboardData);
        setOpportunities(opportunityData);
        setNotifications(notificationData);
        setSavedViews(savedViewData);
        setRecommendationHistory(recommendationHistoryData.slice(0, 6));
        setTaskDrafts(
          Object.fromEntries(
            dashboardData.due_today_tasks.map((task) => [
              task.id,
              { due_date: toDateTimeLocal(task.due_date), priority: task.priority },
            ]),
          ),
        );
        setAssistantListingId((current) => current ?? listingData[0]?.id ?? null);
      })
      .catch((err: Error) => {
        if (options?.fatal) {
          setFatalError(err.message);
          return;
        }
        notifyError(err.message);
      });
  }

  useEffect(() => {
    loadWorkspace({ fatal: true });
  }, []);

  useEffect(() => {
    const workflow = consumeAssistantWorkflow();
    if (!workflow) {
      return;
    }
    applyStudioWorkflow(workflow);
  }, []);

  useEffect(() => {
    loadHistoryEntries();
  }, [historyFilter, historySearch]);

  useEffect(() => {
    if (!assistantListingId) {
      setSelectedListingDetail(null);
      return;
    }
    fetchJson<ListingDetail>(`/listings/${assistantListingId}`)
      .then(setSelectedListingDetail)
      .catch(() => setSelectedListingDetail(null));
  }, [assistantListingId]);

  const filteredListings = useMemo(() => {
    return listings.filter((listing) => {
      const matchesFilter = filter === 'all' || listing.status === filter;
      const needle = search.trim().toLowerCase();
      const matchesSearch = !needle || [
        listing.address,
        listing.city,
        listing.neighborhood,
        listing.property_type,
      ].join(' ').toLowerCase().includes(needle);
      const matchesCity = !cityFilter.trim() || listing.city.toLowerCase().includes(cityFilter.trim().toLowerCase());
      const matchesBeds = !minBeds || listing.beds >= Number(minBeds);
      const matchesBaths = !minBaths || listing.baths >= Number(minBaths);
      const matchesPrice = !minPrice || listing.price >= Number(minPrice);
      return matchesFilter && matchesSearch && matchesCity && matchesBeds && matchesBaths && matchesPrice;
    });
  }, [cityFilter, filter, listings, minBaths, minBeds, minPrice, search]);

  const summary = stats
    ? [
        { label: 'Inventory', value: `${stats.total_listings}`, detail: `${stats.active_listings} active` },
        { label: 'Lead Flow', value: `${stats.metrics.new_leads}`, detail: `${stats.total_leads} total leads` },
        { label: 'Pipeline Value', value: currency.format(stats.metrics.pipeline_value), detail: `${stats.metrics.pending_deals} pending deals` },
      ]
    : [];

  function launchAssistant(prompt: string) {
    window.dispatchEvent(new CustomEvent('assistant:set-context', {
      detail: {
        open: true,
        prompt,
        context: assistantListingId
          ? { route: '/workspace', entity_type: 'listing', entity_id: assistantListingId }
          : { route: '/workspace' },
      },
    }));
  }

  if (fatalError) {
    return <main className={styles.state}>Workspace unavailable: {fatalError}</main>;
  }

  if (!stats) {
    return <main className={styles.state}>Loading workspace...</main>;
  }

  async function createTaskFromOpportunity(opportunity: Opportunity) {
    setOpportunityBusyId(opportunity.id);
    try {
      await sendJson('/tasks', {
        title: opportunity.title,
        due_date: new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
        priority: opportunity.priority === 'high' ? 'high' : 'medium',
        status: 'open',
        related_entity_type: 'listing',
        related_entity_id: opportunity.listing_id,
        notes: opportunity.summary,
      });
      notifySuccess(`Task created from opportunity: ${opportunity.title}`);
      await loadWorkspace();
    } catch (taskError) {
      notifyError(taskError instanceof Error ? taskError.message : 'Unable to create opportunity task.');
    } finally {
      setOpportunityBusyId(null);
    }
  }

  async function saveTask(task: TaskItem) {
    const draft = taskDrafts[task.id];
    if (!draft) {
      return;
    }
    setOpportunityBusyId(`task-save-${task.id}`);
    try {
      await updateJson(`/tasks/${task.id}`, {
        due_date: new Date(draft.due_date).toISOString(),
        priority: draft.priority,
      });
      notifySuccess(`Updated ${task.title}.`);
      await loadWorkspace();
    } catch (taskError) {
      notifyError(taskError instanceof Error ? taskError.message : 'Unable to update task.');
    } finally {
      setOpportunityBusyId(null);
    }
  }

  async function completeTask(task: TaskItem) {
    setOpportunityBusyId(`task-done-${task.id}`);
    try {
      await updateJson(`/tasks/${task.id}`, { status: 'completed' });
      notifySuccess(`Completed ${task.title}.`);
      await loadWorkspace();
    } catch (taskError) {
      notifyError(taskError instanceof Error ? taskError.message : 'Unable to complete task.');
    } finally {
      setOpportunityBusyId(null);
    }
  }

  async function createRecoveryTaskFromDeal(deal: DashboardStats['at_risk_deals'][number]) {
    setOpportunityBusyId(`deal-${deal.id}`);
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
      notifySuccess(`Recovery task created for ${deal.client_name || deal.title}.`);
      await loadWorkspace();
    } catch (dealError) {
      notifyError(dealError instanceof Error ? dealError.message : 'Unable to create recovery task.');
    } finally {
      setOpportunityBusyId(null);
    }
  }

  async function updateRecommendationState(recommendation: DashboardStats['recommendations'][number], status: 'done' | 'snoozed' | 'not_relevant') {
    setRecommendationBusyId(recommendation.id);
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
      notifySuccess(
        status === 'done'
          ? 'Recommendation cleared from today queue.'
          : status === 'snoozed'
            ? 'Recommendation snoozed for four hours.'
            : 'Recommendation hidden for now.',
      );
      await loadWorkspace();
    } catch (recommendationError) {
      notifyError(recommendationError instanceof Error ? recommendationError.message : 'Unable to update recommendation.');
    } finally {
      setRecommendationBusyId(null);
    }
  }

  async function refreshWatch(watchId: string) {
    setWatchBusyId(watchId);
    try {
      await sendJson(`/mls/watches/${watchId}/refresh`, {});
      notifySuccess('MLS watch refreshed.');
      await loadWorkspace();
    } catch (watchError) {
      notifyError(watchError instanceof Error ? watchError.message : 'Unable to refresh MLS watch.');
    } finally {
      setWatchBusyId(null);
    }
  }

  async function updateWatchStatus(watchId: string, status: 'active' | 'paused') {
    setWatchBusyId(watchId);
    try {
      await sendJson(`/mls/watches/${watchId}/status?status=${status}`, {});
      notifySuccess(status === 'paused' ? 'MLS watch paused.' : 'MLS watch resumed.');
      await loadWorkspace();
    } catch (watchError) {
      notifyError(watchError instanceof Error ? watchError.message : 'Unable to update watch status.');
    } finally {
      setWatchBusyId(null);
    }
  }

  async function openNotification(notification: Notification) {
    setNotificationBusyId(notification.id);
    try {
      if (!notification.read) {
        await sendJson(`/notifications/${notification.id}/read`, {});
      }
      if (notification.action_path) {
        router.push(notification.action_path);
        return;
      }
      await loadWorkspace();
    } catch (notificationError) {
      notifyError(notificationError instanceof Error ? notificationError.message : 'Unable to open notification.');
    } finally {
      setNotificationBusyId(null);
    }
  }

  async function dismissNotification(notification: Notification) {
    setNotificationBusyId(notification.id);
    try {
      await sendJson(`/notifications/${notification.id}/dismiss`, {});
      notifySuccess(`Dismissed notification: ${notification.title}`);
      await loadWorkspace();
    } catch (notificationError) {
      notifyError(notificationError instanceof Error ? notificationError.message : 'Unable to dismiss notification.');
    } finally {
      setNotificationBusyId(null);
    }
  }

  async function copyGeneratedMessage(message: GeneratedMessage) {
    if (!navigator?.clipboard) {
      notifyError('Clipboard access is unavailable.');
      return;
    }
    await navigator.clipboard.writeText(message.body);
    notifySuccess(`Copied: ${message.subject ?? 'Generated message'}`);
  }

  async function saveCurrentView() {
    if (!savedViewName.trim()) {
      notifyError('Name the saved view before saving it.');
      return;
    }
    try {
      await sendJson('/workspace/views', {
        name: savedViewName.trim(),
        route: 'workspace',
        filters: {
          search,
          filter,
          cityFilter,
          minBeds,
          minBaths,
          minPrice,
        },
      });
      setSavedViewName('');
      notifySuccess('Workspace view saved.');
      await loadWorkspace();
    } catch (viewError) {
      notifyError(viewError instanceof Error ? viewError.message : 'Unable to save workspace view.');
    }
  }

  async function deleteSavedView(viewId: string) {
    try {
      await fetchJson(`/workspace/views/${viewId}`, { method: 'DELETE' });
      notifySuccess('Saved view removed.');
      await loadWorkspace();
    } catch (viewError) {
      notifyError(viewError instanceof Error ? viewError.message : 'Unable to remove saved view.');
    }
  }

  function applySavedView(view: SavedView) {
    setSearch(view.filters.search || '');
    setFilter((view.filters.filter as FilterKey) || 'all');
    setCityFilter(view.filters.cityFilter || '');
    setMinBeds(view.filters.minBeds || '');
    setMinBaths(view.filters.minBaths || '');
    setMinPrice(view.filters.minPrice || '');
    notifySuccess(`Applied saved view: ${view.name}`);
  }

  async function handleDraftGenerate() {
    if (studioFiles.length === 0) {
      notifyError('Add at least one property photo to generate a listing draft.');
      return;
    }

    setStudioLoading(true);

    try {
      const images = await Promise.all(studioFiles.map(fileToPayload));
      const draft = await sendJson<ListingStudioDraft>('/listings/drafts/from-images', {
        ...studioForm,
        price: Number(studioForm.price),
        bedrooms: studioForm.bedrooms ? Number(studioForm.bedrooms) : null,
        bathrooms: studioForm.bathrooms ? Number(studioForm.bathrooms) : null,
        square_feet: studioForm.square_feet ? Number(studioForm.square_feet) : null,
        lot_size_sqft: studioForm.lot_size_sqft ? Number(studioForm.lot_size_sqft) : null,
        images,
      });
      setStudioDraft(draft);
      notifySuccess('Draft generated. Review extracted facts before committing inventory changes.');
    } catch (draftError) {
      notifyError(draftError instanceof Error ? draftError.message : 'Listing draft generation failed.');
    } finally {
      setStudioLoading(false);
    }
  }

  async function handleDraftCommit() {
    if (!studioDraft) {
      return;
    }

    if (
      studioDraft.facts.bedrooms == null ||
      studioDraft.facts.bathrooms == null ||
      studioDraft.facts.square_feet == null
    ) {
      notifyError('Add verified bedrooms, bathrooms, and square footage before saving the listing.');
      return;
    }

    setStudioSaving(true);

    try {
      await sendJson('/listings/drafts/commit', {
        address: studioForm.address,
        city: studioForm.city,
        neighborhood: studioForm.neighborhood || 'Market area',
        price: Number(studioForm.price),
        property_type: studioDraft.facts.property_type,
        bedrooms: studioDraft.facts.bedrooms,
        bathrooms: studioDraft.facts.bathrooms,
        square_feet: studioDraft.facts.square_feet,
        lot_size_sqft: studioDraft.facts.lot_size_sqft,
        hoa_information: studioForm.hoa_information,
        tone: studioForm.tone,
        image_urls: studioDraft.image_urls,
        features: studioDraft.facts.features,
        upgrades: studioDraft.facts.upgrades,
        neighborhood_highlights: studioDraft.facts.neighborhood_highlights,
        mls_description: studioDraft.mls_description,
        social_version: studioDraft.social_version,
        luxury_version: studioDraft.luxury_version,
        status: 'available',
      });
      await loadWorkspace();
      notifySuccess('Listing saved to inventory. Portal-ready copy is ready below.');
    } catch (commitError) {
      notifyError(commitError instanceof Error ? commitError.message : 'Saving the listing failed.');
    } finally {
      setStudioSaving(false);
    }
  }

  function preloadSelectedListing() {
    if (!selectedListingDetail) {
      notifyError('Select a listing with saved details first.');
      return;
    }
    applyStudioWorkflow(workspaceStudioWorkflowFromListing(selectedListingDetail));
    notifySuccess(`Loaded ${selectedListingDetail.address} into the Zillow Creator.`);
  }

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
      <section className={styles.header}>
        <div>
          <div className={styles.eyebrow}>Agent workspace</div>
          <h1 className={styles.title}>Work the listing flow without carrying every ops panel at once.</h1>
          <p className={styles.subtitle}>
            Keep inventory and listing creation front and center. Supporting signals, saved views, and history stay available when you need them, without taking over the page.
          </p>
        </div>
        <div className={styles.headerActions}>
          <Link href="/dashboard" className={styles.secondaryAction}>Open Dashboard</Link>
        </div>
      </section>

      <section className={styles.summaryGrid}>
        {summary.map((item) => (
          <article key={item.label} className={styles.summaryCard}>
            <span className={styles.summaryLabel}>{item.label}</span>
            <strong className={styles.summaryValue}>{item.value}</strong>
            <span className={styles.summaryDetail}>{item.detail}</span>
          </article>
        ))}
      </section>

      <section className={styles.commandGrid}>
        <div className={styles.studioSection}>
          <article className={styles.studioFormCard}>
            <div className={styles.panelHeader}>
              <h2>AI Zillow Creator</h2>
              <span>{studioFiles.length} photos loaded</span>
            </div>
            <div className={styles.studioFields}>
              <input className={styles.search} value={studioForm.address} onChange={(event) => setStudioForm((current) => ({ ...current, address: event.target.value }))} placeholder="Property address" />
              <input className={styles.search} value={studioForm.city} onChange={(event) => setStudioForm((current) => ({ ...current, city: event.target.value }))} placeholder="City" />
              <input className={styles.search} value={studioForm.neighborhood} onChange={(event) => setStudioForm((current) => ({ ...current, neighborhood: event.target.value }))} placeholder="Neighborhood" />
              <input className={styles.search} value={studioForm.price} onChange={(event) => setStudioForm((current) => ({ ...current, price: event.target.value }))} placeholder="List price" />
              <input className={styles.search} value={studioForm.property_type} onChange={(event) => setStudioForm((current) => ({ ...current, property_type: event.target.value }))} placeholder="Property type" />
              <input className={styles.search} value={studioForm.hoa_information} onChange={(event) => setStudioForm((current) => ({ ...current, hoa_information: event.target.value }))} placeholder="HOA information" />
              <input className={styles.search} value={studioForm.bedrooms} onChange={(event) => setStudioForm((current) => ({ ...current, bedrooms: event.target.value }))} placeholder="Verified bedrooms (optional)" />
              <input className={styles.search} value={studioForm.bathrooms} onChange={(event) => setStudioForm((current) => ({ ...current, bathrooms: event.target.value }))} placeholder="Verified bathrooms (optional)" />
              <input className={styles.search} value={studioForm.square_feet} onChange={(event) => setStudioForm((current) => ({ ...current, square_feet: event.target.value }))} placeholder="Verified square feet (optional)" />
              <input className={styles.search} value={studioForm.lot_size_sqft} onChange={(event) => setStudioForm((current) => ({ ...current, lot_size_sqft: event.target.value }))} placeholder="Lot size sqft (optional)" />
            </div>
            <textarea
              className={styles.studioTextarea}
              value={studioForm.broker_notes}
              onChange={(event) => setStudioForm((current) => ({ ...current, broker_notes: event.target.value }))}
              placeholder="Broker notes: upgrades, lot details, views, parking, outdoor spaces, staging cues, school or location notes that need verification."
            />
            <input
              type="file"
              multiple
              accept="image/*"
              className={styles.fileInput}
              onChange={(event) => setStudioFiles(Array.from(event.target.files ?? []))}
            />
            <div className={styles.filePreviewRow}>
              {studioFiles.map((file) => (
                <span key={`${file.name}-${file.size}`} className={styles.fileChip}>{file.name}</span>
              ))}
            </div>
            <div className={styles.studioActions}>
              <button type="button" className={styles.primaryActionButton} onClick={handleDraftGenerate} disabled={studioLoading}>
                {studioLoading ? 'Generating Draft...' : 'Generate Listing Draft'}
              </button>
              <button type="button" className={styles.secondaryActionButton} onClick={handleDraftCommit} disabled={!studioDraft || studioSaving}>
                {studioSaving ? 'Saving...' : 'Save to Inventory'}
              </button>
            </div>
          </article>

          <article className={styles.studioOutputCard}>
            <div className={styles.panelHeader}>
              <h2>Portal-Ready Draft</h2>
              <span>{studioDraft ? 'Ready for review' : 'Awaiting upload'}</span>
            </div>
            {studioDraft ? (
              <div className={styles.studioOutput}>
                <div className={styles.studioHeadline}>{studioDraft.headline}</div>
                <div className={styles.studioFactGrid}>
                  <div><span>Beds</span><strong>{studioDraft.facts.bedrooms ?? 'Verify'}</strong></div>
                  <div><span>Baths</span><strong>{studioDraft.facts.bathrooms ?? 'Verify'}</strong></div>
                  <div><span>Sqft</span><strong>{studioDraft.facts.square_feet?.toLocaleString() ?? 'Verify'}</strong></div>
                  <div><span>Lot</span><strong>{studioDraft.facts.lot_size_sqft?.toLocaleString() ?? 'Verify'}</strong></div>
                </div>
                <div className={styles.previewGallery}>
                  {studioDraft.image_urls.map((url) => (
                    <div key={url} className={styles.previewTile} style={{ backgroundImage: `linear-gradient(180deg, rgba(255,255,255,0.06), transparent 30%), url(${url})` }} />
                  ))}
                </div>
                <div className={styles.studioNote}>{studioDraft.facts.confidence_summary}</div>
                <div className={styles.copyBlock}>
                  <span>MLS Description</span>
                  <p>{studioDraft.mls_description}</p>
                </div>
                <div className={styles.copyBlock}>
                  <span>Zillow Description</span>
                  <p>{studioDraft.zillow_description}</p>
                </div>
                <div className={styles.copyBlock}>
                  <span>Redfin Description</span>
                  <p>{studioDraft.redfin_description}</p>
                </div>
                <div className={styles.copyBlock}>
                  <span>Feature Cues</span>
                  <p>{studioDraft.facts.features.join(', ') || 'No features extracted yet.'}</p>
                </div>
                <div className={styles.checklist}>
                  {studioDraft.verification_checklist.map((item) => (
                    <div key={item} className={styles.checkItem}>{item}</div>
                  ))}
                </div>
              </div>
            ) : (
              <div className={styles.emptyStudio}>
                Upload listing photos and broker notes to generate a reviewable MLS/Zillow/Redfin draft. Exact facts still need agent verification before publication.
              </div>
            )}
          </article>
        </div>

        <div className={styles.commandRail}>
          <section className={styles.panel}>
            <div className={styles.panelHeader}>
              <h2>Creator Control</h2>
              <span>{assistantListingId ? 'listing aware' : 'workspace context'}</span>
            </div>
            <div className={styles.commandPicker}>
              <select
                className={styles.search}
                value={assistantListingId ?? ''}
                onChange={(event) => setAssistantListingId(event.target.value ? Number(event.target.value) : null)}
              >
                {(filteredListings.length > 0 ? filteredListings : listings).map((listing) => (
                  <option key={listing.id} value={listing.id}>
                    {listing.address} | {listing.city}
                  </option>
                ))}
              </select>
            </div>
            <div className={styles.commandContextCard}>
              <div className={styles.signalTitle}>{selectedListingDetail?.address || 'Select a listing to prefill the creator'}</div>
              <div className={styles.signalBody}>
                {selectedListingDetail
                  ? `${selectedListingDetail.city} | ${selectedListingDetail.neighborhood} | ${currency.format(selectedListingDetail.price)}`
                  : 'Use the selector above or let the assistant send a listing directly into this draft surface.'}
              </div>
              <div className={styles.signalActions}>
                <button type="button" className={styles.inlineActionButton} onClick={preloadSelectedListing}>
                  Load Selected Listing
                </button>
                <button type="button" className={styles.inlineGhostButton} onClick={() => launchAssistant('Draft listing copy for this property.')}>
                  Ask Assistant
                </button>
              </div>
            </div>
            <div className={styles.signalCard}>
              <div className={styles.signalTitle}>Route-aware operations copilot</div>
              <div className={styles.leadMeta}>
                The assistant can now open Workspace with listing facts and prefilled portal copy staged directly in the Zillow Creator.
              </div>
              <div className={styles.signalActions}>
                <button type="button" className={styles.inlineGhostButton} onClick={() => launchAssistant('Open the Zillow Creator for this listing and prefill the draft.')}>
                  Open in Workspace
                </button>
                <button type="button" className={styles.inlineGhostButton} onClick={() => launchAssistant('Send this listing to the Zillow Creator draft.')}>
                  Send to Listing Draft
                </button>
              </div>
            </div>
          </section>

          <section className={styles.panel}>
            <div className={styles.panelHeader}>
              <h2>Persistent Listing Kit</h2>
              <span>{selectedListingDetail?.generated_assets.length ?? 0} saved</span>
            </div>
            {selectedListingDetail?.generated_assets.length ? (
              <div className={styles.signalList}>
                {selectedListingDetail.generated_assets.map((message) => (
                  <GeneratedMessageCard key={message.id} message={message} onAction={() => copyGeneratedMessage(message)} />
                ))}
              </div>
            ) : (
              <div className={styles.emptyStudio}>
                Select a listing and generate its listing kit from the property workspace to keep reusable content stored with the listing.
              </div>
            )}
          </section>
        </div>
      </section>

      <section className={styles.signalGrid}>
        <article className={styles.signalPanel}>
          <div className={styles.panelHeader}>
            <h2>Today Queue</h2>
            <span>{stats.recommendations.length} ranked</span>
          </div>
          <div className={styles.signalList}>
            {stats.recommendations.slice(0, 4).map((recommendation) => (
              <RecommendationCard
                key={recommendation.id}
                recommendation={recommendation}
                actionLabel={recommendation.cta_label ?? 'Open'}
                actionHref={recommendation.action_path ?? undefined}
                secondaryActionLabel="Snooze"
                onSecondaryAction={() => updateRecommendationState(recommendation, 'snoozed')}
                tertiaryActionLabel="Done"
                onTertiaryAction={() => updateRecommendationState(recommendation, 'done')}
                disabled={recommendationBusyId === recommendation.id}
              />
            ))}
          </div>
        </article>

        <details className={styles.signalPanel}>
          <summary className={styles.disclosureSummary}>Opportunity finder</summary>
          <div className={styles.panelHeader}>
            <h2>Opportunity Finder</h2>
            <span>{opportunities.length} surfaced</span>
          </div>
          <div className={styles.signalList}>
            {opportunities.map((opportunity) => (
              <article key={opportunity.id} className={styles.signalCard}>
                <div className={styles.signalHeader}>
                  <div>
                    <div className={styles.signalTitle}>{opportunity.title}</div>
                    <div className={styles.signalBody}>{opportunity.summary}</div>
                  </div>
                  <ScoreBadge value={opportunity.priority} variant={opportunity.priority} />
                </div>
                <div className={styles.signalActions}>
                  <Link href={`/listings/${opportunity.listing_id}`} className={styles.inlineAction}>Open listing</Link>
                  <button
                    type="button"
                    className={styles.inlineActionButton}
                    onClick={() => createTaskFromOpportunity(opportunity)}
                    disabled={opportunityBusyId !== null}
                  >
                    Create task
                  </button>
                  <button
                    type="button"
                    className={styles.inlineGhostButton}
                    onClick={() => setAssistantListingId(opportunity.listing_id)}
                  >
                    Draft copy
                  </button>
                </div>
              </article>
            ))}
          </div>
        </details>

        <details className={styles.signalPanel}>
          <summary className={styles.disclosureSummary}>Notifications</summary>
          <div className={styles.panelHeader}>
            <h2>Notification Center</h2>
            <span>{notifications.length} active</span>
          </div>
          <div className={styles.signalList}>
            {notifications.map((notification) => (
              <div key={notification.id} className={styles.notificationWrap}>
                <NotificationItem
                  notification={notification}
                  actionLabel={notification.action_path ? 'Open' : notification.read ? 'Dismiss' : 'Mark Read'}
                  secondaryActionLabel={notification.action_path ? (notification.read ? 'Dismiss' : 'Dismiss') : undefined}
                  disabled={notificationBusyId !== null}
                  onAction={() => (notification.action_path || !notification.read ? openNotification(notification) : dismissNotification(notification))}
                  onSecondaryAction={notification.action_path ? () => dismissNotification(notification) : undefined}
                />
              </div>
            ))}
          </div>
        </details>

        <details className={styles.signalPanel}>
          <summary className={styles.disclosureSummary}>Task radar</summary>
          <div className={styles.panelHeader}>
            <h2>Task Radar</h2>
            <span>{stats.due_today_tasks.length} due today</span>
          </div>
          <div className={styles.signalList}>
            {stats.due_today_tasks.length ? (
              stats.due_today_tasks.map((task) => (
                <article key={task.id} className={styles.signalCard}>
                  <div className={styles.signalTitle}>{task.title}</div>
                  <div className={styles.signalBody}>{task.notes || `${task.priority} priority ${task.related_entity_type} task`}</div>
                  <div className={styles.taskEditGrid}>
                    <input
                      type="datetime-local"
                      className={styles.search}
                      value={taskDrafts[task.id]?.due_date ?? ''}
                      onChange={(event) =>
                        setTaskDrafts((current) => ({
                          ...current,
                          [task.id]: { due_date: event.target.value, priority: current[task.id]?.priority ?? task.priority },
                        }))
                      }
                    />
                    <select
                      className={styles.search}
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
                  </div>
                  <div className={styles.signalActions}>
                    <Link href={taskPath(task)} className={styles.inlineAction}>Open</Link>
                    <button type="button" className={styles.inlineGhostButton} onClick={() => saveTask(task)} disabled={opportunityBusyId === `task-save-${task.id}`}>
                      Save
                    </button>
                    <button type="button" className={styles.inlineActionButton} onClick={() => completeTask(task)} disabled={opportunityBusyId === `task-done-${task.id}`}>
                      Done
                    </button>
                  </div>
                </article>
              ))
            ) : (
              <div className={styles.signalCard}>No due-today tasks are active right now.</div>
            )}
          </div>
        </details>

        <details className={styles.signalPanel}>
          <summary className={styles.disclosureSummary}>MLS watchboard</summary>
          <div className={styles.panelHeader}>
            <h2>MLS Watchboard</h2>
            <span>{stats.mls_watch_summaries.length} watches</span>
          </div>
          <div className={styles.signalList}>
            {stats.mls_watch_summaries.length ? (
              stats.mls_watch_summaries.map((watch) => (
                <article key={watch.id} className={styles.signalCard}>
                  <div className={styles.signalHeader}>
                    <div>
                      <div className={styles.signalTitle}>{watch.name}</div>
                      <div className={styles.signalBody}>
                        {watch.result_count} listings scanned · {watch.high_fit_count} high-fit matches
                      </div>
                      <div className={styles.watchMeta}>
                        Cache {watch.cache_status ?? 'empty'} · {watch.event_count ?? 0} events · {watch.last_refreshed_at ? `updated ${new Date(watch.last_refreshed_at).toLocaleString()}` : 'never refreshed'}
                      </div>
                    </div>
                    <ScoreBadge value={watch.high_fit_count} variant={watch.high_fit_count > 0 ? 'high' : 'low'} />
                  </div>
                  <div className={styles.signalActions}>
                    <Link href="/mls" className={styles.inlineAction}>Open MLS</Link>
                    <button
                      type="button"
                      className={styles.inlineActionButton}
                      onClick={() => refreshWatch(watch.id)}
                      disabled={watchBusyId === watch.id}
                    >
                      Refresh
                    </button>
                    <button
                      type="button"
                      className={styles.inlineGhostButton}
                      onClick={() => updateWatchStatus(watch.id, watch.watch_status === 'paused' ? 'active' : 'paused')}
                      disabled={watchBusyId === watch.id}
                    >
                      {watch.watch_status === 'paused' ? 'Resume' : 'Pause'}
                    </button>
                  </div>
                </article>
              ))
            ) : (
              <div className={styles.signalCard}>Save MLS searches to activate external inventory watches.</div>
            )}
          </div>
        </details>

        <details className={styles.signalPanel}>
          <summary className={styles.disclosureSummary}>Recently resolved</summary>
          <div className={styles.panelHeader}>
            <h2>Recently Resolved</h2>
            <span>{recommendationHistory.length} recorded</span>
          </div>
          <div className={styles.signalList}>
            {recommendationHistory.length ? (
              recommendationHistory.map((item) => (
                <article key={`${item.id}-${item.updated_at ?? item.acknowledged_at ?? 'na'}`} className={styles.signalCard}>
                  <div className={styles.signalTitle}>{item.title || item.id}</div>
                  <div className={styles.signalBody}>{item.reason || 'No reason stored.'}</div>
                  <div className={styles.watchMeta}>
                    {item.resolved_task_title ? `Resolved with ${item.resolved_task_title}` : item.last_action || item.status || 'handled'}
                  </div>
                  <div className={styles.signalActions}>
                    {item.resolution_path ? <Link href={item.resolution_path} className={styles.inlineAction}>Open task</Link> : null}
                    {!item.resolution_path && item.action_path ? <Link href={item.action_path} className={styles.inlineGhostButton}>Open record</Link> : null}
                  </div>
                </article>
              ))
            ) : (
              <div className={styles.signalCard}>Resolved recommendations and task-linked actions will show up here.</div>
            )}
          </div>
        </details>
      </section>

      <section className={styles.controlGrid}>
        <section className={styles.toolbar}>
          <label className={styles.searchWrap}>
            <span className={styles.searchLabel}>Search listings</span>
            <input
              aria-label="Search history"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search by address, city, neighborhood, or type"
              className={styles.search}
            />
          </label>
          <label className={styles.searchWrap}>
            <span className={styles.searchLabel}>City</span>
            <input value={cityFilter} onChange={(event) => setCityFilter(event.target.value)} placeholder="Los Angeles" className={styles.search} />
          </label>
          <label className={styles.searchWrap}>
            <span className={styles.searchLabel}>Min Price</span>
            <input value={minPrice} onChange={(event) => setMinPrice(event.target.value)} placeholder="900000" className={styles.search} />
          </label>
          <label className={styles.searchWrap}>
            <span className={styles.searchLabel}>Min Beds</span>
            <input value={minBeds} onChange={(event) => setMinBeds(event.target.value)} placeholder="3" className={styles.search} />
          </label>
          <label className={styles.searchWrap}>
            <span className={styles.searchLabel}>Min Baths</span>
            <input value={minBaths} onChange={(event) => setMinBaths(event.target.value)} placeholder="2" className={styles.search} />
          </label>
          <div className={styles.filters}>
            {(['all', 'available', 'pending', 'sold'] as const).map((value) => (
              <button
                key={value}
                type="button"
                className={filter === value ? styles.filterActive : styles.filterButton}
                onClick={() => setFilter(value)}
              >
                {value === 'all' ? 'All' : value.charAt(0).toUpperCase() + value.slice(1)}
              </button>
            ))}
          </div>
        </section>

        <details className={styles.savedViewsPanel}>
          <summary className={styles.disclosureSummary}>Saved views</summary>
          <div className={styles.savedViewsComposer}>
            <input
              className={styles.search}
              value={savedViewName}
              onChange={(event) => setSavedViewName(event.target.value)}
              placeholder="High-demand listings"
            />
            <button type="button" className={styles.inlineActionButton} onClick={saveCurrentView}>Save Current View</button>
          </div>
          <div className={styles.savedViewsList}>
            {savedViews.map((view) => (
              <article key={view.id} className={styles.savedViewItem}>
                <div>
                  <div className={styles.signalTitle}>{view.name}</div>
                  <div className={styles.leadMeta}>{new Date(view.created_at).toLocaleString()}</div>
                </div>
                <div className={styles.signalActions}>
                  <button type="button" className={styles.inlineActionButton} onClick={() => applySavedView(view)}>Apply</button>
                  <button type="button" className={styles.inlineGhostButton} onClick={() => deleteSavedView(view.id)}>Delete</button>
                </div>
              </article>
            ))}
          </div>
        </details>
      </section>

      <section className={styles.contentGrid}>
        <div className={styles.inventoryPanel}>
          <div className={styles.panelHeader}>
            <h2>Listing Inventory</h2>
            <span>{filteredListings.length} visible</span>
          </div>
          <div className={styles.inventoryGrid}>
            {filteredListings.map((listing) => (
              <Link key={listing.id} href={`/listings/${listing.id}`} className={styles.inventoryLink}>
                <PropertyCard {...listing} />
              </Link>
            ))}
          </div>
        </div>

        <details className={styles.panel}>
          <summary className={styles.disclosureSummary}>Related activity</summary>
          <div className={styles.sideStack}>
          <section className={styles.detailPanel}>
            <div className={styles.panelHeader}>
              <h2>Lead Visibility</h2>
              <span>{leads.length} tracked</span>
            </div>
            <div className={styles.leadList}>
              {leads.slice(0, 8).map((lead) => (
                <article key={lead.id} className={styles.leadItem}>
                  <div>
                    <div className={styles.leadName}>{lead.name}</div>
                    <div className={styles.leadMeta}>{lead.property_address}</div>
                  </div>
                  <div className={styles.leadStatus}>{lead.stage.replace('_', ' ')}</div>
                </article>
              ))}
              </div>
            </section>

          <section className={styles.detailPanel}>
            <div className={styles.panelHeader}>
              <h2>At-Risk Deals</h2>
              <span>{stats.at_risk_deals.length} flagged</span>
            </div>
            <div className={styles.signalList}>
              {stats.at_risk_deals.length ? (
                stats.at_risk_deals.map((deal) => (
                  <article key={deal.id} className={styles.signalCard}>
                    <div className={styles.signalHeader}>
                      <div>
                        <div className={styles.signalTitle}>{deal.client_name || deal.title}</div>
                        <div className={styles.signalBody}>{deal.next_action || 'No next action logged yet.'}</div>
                      </div>
                      <ScoreBadge value={deal.confidence_label || 'watch'} variant={deal.at_risk ? 'low' : 'medium'} />
                    </div>
                    <div className={styles.signalActions}>
                      <Link href={dealPath(deal)} className={styles.inlineAction}>Open deal</Link>
                      <button type="button" className={styles.inlineActionButton} onClick={() => createRecoveryTaskFromDeal(deal)} disabled={opportunityBusyId === `deal-${deal.id}`}>
                        Recovery task
                      </button>
                    </div>
                  </article>
                ))
              ) : (
                <div className={styles.signalCard}>No at-risk deals are flagged right now.</div>
              )}
            </div>
          </section>

          <section className={styles.detailPanel}>
            <div className={styles.panelHeader}>
              <h2>Recent History</h2>
              <span>{history.length} visible</span>
            </div>
            <div className={styles.historyToolbar}>
              <label className={styles.searchWrap}>
                <span className={styles.searchLabel}>Search history</span>
                <input
                  aria-label="Search history"
                  value={historySearch}
                  onChange={(event) => setHistorySearch(event.target.value)}
                  placeholder="Ocean, Jamie, ADU, condo"
                  className={styles.search}
                />
              </label>
              <div className={styles.filters}>
                {(['all', 'listing', 'lead', 'investment'] as const).map((value) => (
                  <button
                    key={value}
                    type="button"
                    className={historyFilter === value ? styles.filterActive : styles.filterButton}
                    onClick={() => setHistoryFilter(value)}
                  >
                    {value === 'all' ? 'All' : value.charAt(0).toUpperCase() + value.slice(1)}
                  </button>
                ))}
              </div>
            </div>
            <div className={styles.historyList}>
              {history.length ? (
                history.map((entry, index) => (
                  <article key={`${entry.kind}-${entry.created_at}-${index}`} className={styles.historyItem}>
                    <div className={styles.historyKind}>{entry.kind}</div>
                    <div className={styles.historyText}>{historyPrimaryText(entry)}</div>
                    <div className={styles.historyDetail}>{historySecondaryText(entry)}</div>
                    <div className={styles.historyMeta}>{new Date(entry.created_at).toLocaleString()}</div>
                  </article>
                ))
              ) : (
                <div className={styles.emptyStudio}>No saved history matches the current filters.</div>
              )}
            </div>
          </section>
          </div>
        </details>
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

function historyPrimaryText(entry: HistoryEntry) {
  if (entry.kind === 'listing') {
    return stringValue(entry.input.address) || stringValue(entry.input.city) || 'Listing draft generated';
  }
  if (entry.kind === 'lead') {
    return stringValue(entry.input.lead_name) || stringValue(entry.input.email) || 'Lead reply generated';
  }
  if (entry.kind === 'investment') {
    const propertyPrice = numericValue(entry.input.property_price);
    if (propertyPrice != null) {
      return currency.format(propertyPrice);
    }
    return stringValue(entry.input.address) || 'Investment analysis generated';
  }
  return 'Saved history entry';
}

function historySecondaryText(entry: HistoryEntry) {
  if (entry.kind === 'listing') {
    return [stringValue(entry.input.neighborhood), stringValue(entry.input.property_type)].filter(Boolean).join(' | ') || 'Listing copy and channel outputs saved.';
  }
  if (entry.kind === 'lead') {
    return stringValue(entry.input.question) || stringValue(entry.output?.reply) || 'Lead follow-up draft stored.';
  }
  if (entry.kind === 'investment') {
    return stringValue(entry.output?.summary) || stringValue(entry.output?.analysis) || 'Investment underwriting snapshot stored.';
  }
  return 'History entry saved.';
}

function stringValue(value: unknown) {
  return typeof value === 'string' && value.trim() ? value.trim() : '';
}

function numericValue(value: unknown) {
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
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
        'Verify bedrooms, bathrooms, square footage, and lot size facts.',
        'Review Zillow, Redfin, and MLS language before publication.',
      ],
    },
  };
}
