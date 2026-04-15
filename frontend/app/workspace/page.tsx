'use client';

import Link from 'next/link';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { useEffect, useMemo, useState } from 'react';

import GeneratedMessageCard from '@/components/ui/GeneratedMessageCard';
import ScoreBadge from '@/components/ui/ScoreBadge';
import ToastStack from '@/components/ui/ToastStack';
import VirtualList from '@/components/ui/VirtualList';
import { useToastStack } from '@/hooks/useToastStack';
import { consumeAssistantWorkflow } from '@/lib/assistantWorkflow';
import { registerAssistantPageContext } from '@/lib/assistantPageContext';
import { fetchJson, sendJson, updateJson } from '@/lib/api';
import { formatCurrencyValue, useClientLocale } from '@/lib/locale';
import { buildQueryRoute } from '@/lib/queryState';
import type {
  AssistantPageContext,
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
  SavedView,
  TaskItem,
} from '@/types/dashboard';

import styles from './page.module.css';

type FilterKey = 'all' | ListingStatus;
type HistoryFilterKey = 'all' | 'listing' | 'lead' | 'investment';
type OperationsQueue = 'inventory' | 'opportunities' | 'notifications' | 'task_radar' | 'at_risk' | 'history';

type HistoryViewItem = {
  key: string;
  entry: HistoryEntry;
};

const operationsQueues: Array<{ id: OperationsQueue; label: string; hint: string }> = [
  { id: 'inventory', label: 'Inventory', hint: 'Search and work live listing stock.' },
  { id: 'opportunities', label: 'Opportunities', hint: 'Signals worth turning into motion.' },
  { id: 'notifications', label: 'Notifications', hint: 'Unread and active system prompts.' },
  { id: 'task_radar', label: 'Task Radar', hint: 'Due-today follow-through and saves.' },
  { id: 'at_risk', label: 'At-Risk Deals', hint: 'Recovery work that needs intervention.' },
  { id: 'history', label: 'History', hint: 'Recently generated and saved outputs.' },
];
const operationsQueueValues = operationsQueues.map((queue) => queue.id);
const historyFilterValues: HistoryFilterKey[] = ['all', 'listing', 'lead', 'investment'];
const listingFilterValues: FilterKey[] = ['all', 'available', 'pending', 'sold'];

const WORKSPACE_BOOTSTRAP_TIMEOUT_MS = 15000;

async function fetchWorkspaceResource<T>(path: string, timeoutMs = WORKSPACE_BOOTSTRAP_TIMEOUT_MS): Promise<T> {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetchJson<T>(path, { signal: controller.signal });
  } finally {
    window.clearTimeout(timeoutId);
  }
}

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

function parseOperationsQueue(value: string | null): OperationsQueue {
  return operationsQueueValues.includes(value as OperationsQueue) ? (value as OperationsQueue) : 'inventory';
}

function parseHistoryFilter(value: string | null): HistoryFilterKey {
  return historyFilterValues.includes(value as HistoryFilterKey) ? (value as HistoryFilterKey) : 'all';
}

function parseListingFilter(value: string | null): FilterKey {
  return listingFilterValues.includes(value as FilterKey) ? (value as FilterKey) : 'all';
}

export default function WorkspacePage() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const locale = useClientLocale();
  const queryState = useMemo(() => {
    const search = searchParams.get('search') ?? '';
    const city = searchParams.get('city') ?? '';
    const minBeds = searchParams.get('beds') ?? '';
    const minBaths = searchParams.get('baths') ?? '';
    const minPrice = searchParams.get('price') ?? '';
    const filter = parseListingFilter(searchParams.get('status'));
    return {
      activeWorkspaceQueue: parseOperationsQueue(searchParams.get('queue')),
      search,
      historySearch: searchParams.get('historySearch') ?? '',
      historyFilter: parseHistoryFilter(searchParams.get('historyFilter')),
      filter,
      cityFilter: city,
      minBeds,
      minBaths,
      minPrice,
      showMoreFilters: Boolean(minBeds || minBaths || minPrice || filter !== 'all'),
    };
  }, [searchParams]);
  const [activeWorkspaceQueue, setActiveWorkspaceQueue] = useState<OperationsQueue>(queryState.activeWorkspaceQueue);
  const [showMoreFilters, setShowMoreFilters] = useState(queryState.showMoreFilters);
  const [listings, setListings] = useState<ListingCard[]>([]);
  const [leads, setLeads] = useState<LeadSummary[]>([]);
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [opportunities, setOpportunities] = useState<Opportunity[]>([]);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [search, setSearch] = useState(queryState.search);
  const [historySearch, setHistorySearch] = useState(queryState.historySearch);
  const [historyFilter, setHistoryFilter] = useState<HistoryFilterKey>(queryState.historyFilter);
  const [filter, setFilter] = useState<FilterKey>(queryState.filter);
  const [cityFilter, setCityFilter] = useState(queryState.cityFilter);
  const [minBeds, setMinBeds] = useState(queryState.minBeds);
  const [minBaths, setMinBaths] = useState(queryState.minBaths);
  const [minPrice, setMinPrice] = useState(queryState.minPrice);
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
  const [selectedOpportunityId, setSelectedOpportunityId] = useState<string | null>(null);
  const [selectedNotificationId, setSelectedNotificationId] = useState<string | null>(null);
  const [selectedTaskId, setSelectedTaskId] = useState<number | null>(null);
  const [selectedDealId, setSelectedDealId] = useState<number | null>(null);
  const [selectedHistoryKey, setSelectedHistoryKey] = useState<string | null>(null);
  const [notificationBusyId, setNotificationBusyId] = useState<string | null>(null);
  const [opportunityBusyId, setOpportunityBusyId] = useState<string | null>(null);
  const [recommendationBusyId, setRecommendationBusyId] = useState<string | null>(null);
  const [watchBusyId, setWatchBusyId] = useState<string | null>(null);
  const [savedViews, setSavedViews] = useState<SavedView[]>([]);
  const [savedViewName, setSavedViewName] = useState('');
  const [taskDrafts, setTaskDrafts] = useState<Record<number, { due_date: string; priority: TaskItem['priority'] }>>({});
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();
  const formatCurrency = (value: number | null | undefined) => formatCurrencyValue(value ?? 0, locale);

  useEffect(() => {
    setActiveWorkspaceQueue((current) => current === queryState.activeWorkspaceQueue ? current : queryState.activeWorkspaceQueue);
    setSearch((current) => current === queryState.search ? current : queryState.search);
    setHistorySearch((current) => current === queryState.historySearch ? current : queryState.historySearch);
    setHistoryFilter((current) => current === queryState.historyFilter ? current : queryState.historyFilter);
    setFilter((current) => current === queryState.filter ? current : queryState.filter);
    setCityFilter((current) => current === queryState.cityFilter ? current : queryState.cityFilter);
    setMinBeds((current) => current === queryState.minBeds ? current : queryState.minBeds);
    setMinBaths((current) => current === queryState.minBaths ? current : queryState.minBaths);
    setMinPrice((current) => current === queryState.minPrice ? current : queryState.minPrice);
    setShowMoreFilters((current) => current === queryState.showMoreFilters ? current : queryState.showMoreFilters);
  }, [queryState.activeWorkspaceQueue, queryState.cityFilter, queryState.filter, queryState.historyFilter, queryState.historySearch, queryState.minBaths, queryState.minBeds, queryState.minPrice, queryState.search, queryState.showMoreFilters]);

  useEffect(() => {
    const nextRoute = buildQueryRoute(pathname, searchParams, {
      queue: activeWorkspaceQueue !== 'inventory' ? activeWorkspaceQueue : null,
      search: search.trim() || null,
      historySearch: historySearch.trim() || null,
      historyFilter: historyFilter !== 'all' ? historyFilter : null,
      status: filter !== 'all' ? filter : null,
      city: cityFilter.trim() || null,
      beds: minBeds || null,
      baths: minBaths || null,
      price: minPrice || null,
    });
    const currentQuery = searchParams.toString();
    const currentRoute = currentQuery ? `${pathname}?${currentQuery}` : pathname;
    if (nextRoute !== currentRoute) {
      router.replace(nextRoute, { scroll: false });
    }
  }, [activeWorkspaceQueue, cityFilter, filter, historyFilter, historySearch, minBaths, minBeds, minPrice, pathname, router, search, searchParams]);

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

  function loadWorkspace(options?: { fatal?: boolean }) {
    return Promise.allSettled([
      fetchWorkspaceResource<ListingCard[]>('/listings'),
      fetchWorkspaceResource<LeadSummary[]>('/leads'),
      fetchWorkspaceResource<HistoryEntry[]>('/history/recent?limit=24'),
      fetchWorkspaceResource<DashboardStats>('/dashboard/stats'),
      fetchWorkspaceResource<Opportunity[]>('/listings/feed/opportunities'),
      fetchWorkspaceResource<Notification[]>('/notifications'),
      fetchWorkspaceResource<SavedView[]>('/workspace/views'),
    ])
      .then(([listingResult, leadResult, historyResult, dashboardResult, opportunityResult, notificationResult, savedViewResult]) => {
        const listingData = listingResult.status === 'fulfilled' ? listingResult.value : [];
        const leadData = leadResult.status === 'fulfilled' ? leadResult.value : [];
        const historyData = historyResult.status === 'fulfilled' ? historyResult.value : [];
        const dashboardData = dashboardResult.status === 'fulfilled' ? dashboardResult.value : null;
        const opportunityData = opportunityResult.status === 'fulfilled' ? opportunityResult.value : [];
        const notificationData = notificationResult.status === 'fulfilled' ? notificationResult.value : [];
        const savedViewData = savedViewResult.status === 'fulfilled' ? savedViewResult.value : [];

        const coreFailed =
          listingResult.status === 'rejected'
          && leadResult.status === 'rejected'
          && historyResult.status === 'rejected'
          && dashboardResult.status === 'rejected';
        if (coreFailed) {
          const firstError = [listingResult, leadResult, historyResult, dashboardResult]
            .find((result) => result.status === 'rejected');
          const message = firstError?.status === 'rejected'
            ? firstError.reason instanceof Error
              ? firstError.reason.message
              : 'Unable to load workspace.'
            : 'Unable to load workspace.';
          if (options?.fatal) {
            setFatalError(message);
            return;
          }
          notifyError(message);
          return;
        }

        setFatalError(null);
        setListings(listingData);
        setLeads(leadData);
        setHistory(historyData);
        setStats(dashboardData);
        setOpportunities(opportunityData);
        setNotifications(notificationData);
        setSavedViews(savedViewData);
        setTaskDrafts(
          Object.fromEntries(
            (dashboardData?.due_today_tasks ?? []).map((task) => [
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
      const matchesSearch = !needle || [listing.address, listing.city, listing.neighborhood, listing.property_type].join(' ').toLowerCase().includes(needle);
      const matchesCity = !cityFilter.trim() || listing.city.toLowerCase().includes(cityFilter.trim().toLowerCase());
      const matchesBeds = !minBeds || listing.beds >= Number(minBeds);
      const matchesBaths = !minBaths || listing.baths >= Number(minBaths);
      const matchesPrice = !minPrice || listing.price >= Number(minPrice);
      return matchesFilter && matchesSearch && matchesCity && matchesBeds && matchesBaths && matchesPrice;
    });
  }, [cityFilter, filter, listings, minBaths, minBeds, minPrice, search]);

  useEffect(() => {
    if (activeWorkspaceQueue !== 'inventory') {
      return;
    }
    if (!filteredListings.length) {
      return;
    }
    if (!assistantListingId || !filteredListings.some((listing) => listing.id === assistantListingId)) {
      setAssistantListingId(filteredListings[0].id);
    }
  }, [activeWorkspaceQueue, assistantListingId, filteredListings]);

  const historyItems = useMemo<HistoryViewItem[]>(() => {
    return history.map((entry, index) => ({
      key: `${entry.kind}-${entry.created_at}-${index}`,
      entry,
    }));
  }, [history]);

  const filteredHistoryItems = useMemo(() => {
    const searchNeedle = historySearch.trim().toLowerCase();
    return historyItems.filter((item) => {
      const matchesKind = historyFilter === 'all' || item.entry.kind === historyFilter;
      const haystack = [historyPrimaryText(item.entry, locale), historySecondaryText(item.entry), JSON.stringify(item.entry.input), JSON.stringify(item.entry.output ?? {})].join(' ').toLowerCase();
      return matchesKind && (!searchNeedle || haystack.includes(searchNeedle));
    });
  }, [historyFilter, historyItems, historySearch, locale]);

  const queueCounts = useMemo<Record<OperationsQueue, number>>(() => ({
    inventory: filteredListings.length,
    opportunities: opportunities.length,
    notifications: notifications.length,
    task_radar: stats?.due_today_tasks.length ?? 0,
    at_risk: stats?.at_risk_deals.length ?? 0,
    history: historyItems.length,
  }), [filteredListings.length, historyItems.length, notifications.length, opportunities.length, stats]);

  const selectedOpportunity = useMemo(
    () => opportunities.find((item) => item.id === selectedOpportunityId) ?? opportunities[0] ?? null,
    [opportunities, selectedOpportunityId],
  );
  const selectedNotification = useMemo(
    () => notifications.find((item) => item.id === selectedNotificationId) ?? notifications[0] ?? null,
    [notifications, selectedNotificationId],
  );
  const selectedTask = useMemo(
    () => stats?.due_today_tasks.find((item) => item.id === selectedTaskId) ?? stats?.due_today_tasks[0] ?? null,
    [selectedTaskId, stats],
  );
  const selectedDeal = useMemo(
    () => stats?.at_risk_deals.find((item) => item.id === selectedDealId) ?? stats?.at_risk_deals[0] ?? null,
    [selectedDealId, stats],
  );
  const selectedHistory = useMemo(
    () => filteredHistoryItems.find((item) => item.key === selectedHistoryKey) ?? filteredHistoryItems[0] ?? null,
    [filteredHistoryItems, selectedHistoryKey],
  );
  const selectedOpportunityListing = useMemo(
    () => (selectedOpportunity ? listings.find((item) => item.id === selectedOpportunity.listing_id) ?? null : null),
    [listings, selectedOpportunity],
  );

  const listingRelatedLeads = useMemo(() => {
    if (!selectedListingDetail) {
      return stats?.hot_leads.slice(0, 1) ?? leads.slice(0, 1);
    }
    const addressNeedle = selectedListingDetail.address.trim().toLowerCase();
    const related = leads.filter((lead) => (lead.property_address ?? '').trim().toLowerCase().includes(addressNeedle));
    return related.length ? related.slice(0, 1) : (stats?.hot_leads.slice(0, 1) ?? leads.slice(0, 1));
  }, [leads, selectedListingDetail, stats]);

  const listingRecommendations = useMemo(() => {
    if (!stats?.recommendations.length) {
      return [];
    }
    if (!selectedListingDetail) {
      return stats.recommendations.slice(0, 1);
    }
    const related = stats.recommendations.filter((recommendation) => {
      const relatedId = recommendation.related_entity_id != null ? String(recommendation.related_entity_id) : null;
      const matchesEntityId = relatedId === String(selectedListingDetail.id);
      const matchesEntityType = recommendation.related_entity_type === 'property';
      const matchesLabel = recommendation.entity_label?.toLowerCase().includes(selectedListingDetail.address.toLowerCase()) ?? false;
      return matchesEntityId || matchesLabel || matchesEntityType;
    });
    return (related.length ? related : stats.recommendations).slice(0, 1);
  }, [selectedListingDetail, stats]);

  const nextTask = stats?.due_today_tasks.find((task) => task.status !== 'completed') ?? null;
  const summary = stats
    ? [
        { label: 'Inventory', value: `${filteredListings.length}`, detail: `${stats.active_listings} active listings` },
        { label: 'Next up', value: nextTask ? formatDueLabel(nextTask.due_date) : 'Clear', detail: nextTask ? nextTask.title : 'No due-today tasks' },
      ]
    : [];
  const hasInventoryFilters = Boolean(search.trim() || cityFilter.trim() || minBeds || minBaths || minPrice || filter !== 'all');

  const assistantPageContext = useMemo<AssistantPageContext>(() => {
    const selectedEntity = selectedListingDetail
      ? {
          type: 'listing',
          id: selectedListingDetail.id,
          label: selectedListingDetail.address,
          route: `/listings/${selectedListingDetail.id}`,
          status: selectedListingDetail.status,
          meta: [
            selectedListingDetail.city,
            selectedListingDetail.neighborhood,
            `${selectedListingDetail.beds} bd`,
            `${selectedListingDetail.baths} ba`,
          ],
        }
      : null;

    const panels = [
      {
        id: 'listing-context',
        title: 'Listing context',
        summary: selectedListingDetail
          ? `${selectedListingDetail.city} · ${selectedListingDetail.neighborhood}`
          : 'No listing selected yet.',
        items: selectedListingDetail
          ? [
              `${selectedListingDetail.property_type}`,
              `${selectedListingDetail.beds} bd · ${selectedListingDetail.baths} ba · ${selectedListingDetail.sqft.toLocaleString()} sqft`,
              `${formatCurrency(selectedListingDetail.price)}`,
            ]
          : [`${filteredListings.length} listings loaded`, `${leads.length} leads loaded`],
      },
      {
        id: 'studio-draft',
        title: 'Draft workspace',
        summary: studioDraft ? 'Draft copy is ready for review.' : 'Listing draft form is open and ready for generation.',
        items: [
          studioDraft?.headline || studioForm.address || 'Listing form ready',
          studioDraft?.facts.confidence_summary || 'Facts still need review before publishing.',
          `${studioFiles.length} file${studioFiles.length === 1 ? '' : 's'} selected`,
        ],
      },
      {
        id: 'saved-assets',
        title: 'Saved kit',
        summary: `${selectedListingDetail?.generated_assets.length ?? 0} saved assets available.`,
        items: (selectedListingDetail?.generated_assets || []).slice(0, 3).map((item) => item.subject || item.type),
      },
      {
        id: 'recommendations',
        title: 'AI recommendations',
        summary: `${listingRecommendations.length} recommendation${listingRecommendations.length === 1 ? '' : 's'} shown.`,
        items: listingRecommendations.slice(0, 1).map((item) => `${item.title}: ${item.reason}`),
      },
    ];

    return {
      page_key: 'workspace',
      page_title: 'Workspace',
      page_summary: selectedListingDetail
        ? `Workspace is focused on ${selectedListingDetail.address} with the listing studio open.`
        : `Workspace shows ${filteredListings.length} listings, ${leads.length} leads, and the studio draft form.`,
      selected_entities: selectedEntity ? [selectedEntity] : [],
      panels,
      visible_actions: [
        'Load Listing',
        'Ask Assistant',
        'Generate Draft',
        'Save to Inventory',
        'Open Listing',
        'Open Studio',
      ],
      visible_text: [
        selectedListingDetail?.address || '',
        selectedListingDetail?.description || '',
        studioDraft?.mls_description || '',
        studioDraft?.zillow_description || '',
        summary.map((item) => `${item.label}: ${item.value}`).join(' | '),
      ].filter(Boolean),
      route_hints: ['workspace', 'listing studio', 'inventory', activeWorkspaceQueue.replace('_', ' ')],
    };
  }, [activeWorkspaceQueue, filteredListings.length, leads.length, listingRecommendations, selectedListingDetail, studioDraft, studioFiles.length, studioForm.address, summary]);

  useEffect(() => registerAssistantPageContext(() => assistantPageContext), [assistantPageContext]);

  function launchAssistant(prompt: string) {
    window.dispatchEvent(
      new CustomEvent('assistant:set-context', {
        detail: {
          open: true,
          prompt,
          context: assistantListingId
            ? { route: '/workspace', entity_type: 'listing', entity_id: assistantListingId, page_context: assistantPageContext }
            : { route: '/workspace', page_context: assistantPageContext },
        },
      }),
    );
  }

  if (fatalError) {
    return <main className={styles.state}>Workspace unavailable: {fatalError}</main>;
  }

  if (!stats) {
    return <main className={styles.state}>Loading workspace...</main>;
  }

  const dashboard = stats;

  async function createTaskFromOpportunity(opportunity: Opportunity) {
    setOpportunityBusyId(opportunity.id);
    try {
      await sendJson('/tasks', {
        title: opportunity.title,
        due_date: new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
        priority: opportunity.priority === 'critical' || opportunity.priority === 'high' ? 'high' : 'medium',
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
        filters: { search, filter, cityFilter, minBeds, minBaths, minPrice },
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
    setShowMoreFilters(false);
    setActiveWorkspaceQueue('inventory');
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
    notifySuccess(`Loaded ${selectedListingDetail.address} into the Studio workspace.`);
  }

  function openStudioForListing(listingId: number) {
    router.push(`/workspace/studio?listing=${listingId}`);
  }

  function renderInventoryQueue() {
    return (
      <>
        <section className={styles.surfaceCard}>
          <div className={styles.panelHeaderCompact}>
            <div>
              <div className={styles.panelEyebrow}>Inventory</div>
              <h2 className={styles.panelTitle}>Search live stock</h2>
            </div>
            <div className={styles.panelDescription}>{filteredListings.length} visible</div>
          </div>

          <div className={styles.filterBar}>
            <label className={styles.searchWrap}>
              <span className={styles.searchLabel}>Search inventory</span>
              <input
                className={styles.textInput}
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Address, neighborhood, city, or property type"
              />
            </label>
            <label className={styles.searchWrap}>
              <span className={styles.searchLabel}>City</span>
              <input
                className={styles.textInput}
                value={cityFilter}
                onChange={(event) => setCityFilter(event.target.value)}
                placeholder="Los Angeles"
              />
            </label>
            <button
              type="button"
              className={styles.moreFiltersToggle}
              aria-expanded={showMoreFilters}
              onClick={() => setShowMoreFilters((current) => !current)}
            >
              More Filters
            </button>
          </div>

          {showMoreFilters ? (
            <div className={styles.moreFiltersGrid}>
              <label className={styles.searchWrap}>
                <span className={styles.searchLabel}>Min Price</span>
                <input className={styles.textInput} value={minPrice} onChange={(event) => setMinPrice(event.target.value)} placeholder="900000" />
              </label>
              <label className={styles.searchWrap}>
                <span className={styles.searchLabel}>Min Beds</span>
                <input className={styles.textInput} value={minBeds} onChange={(event) => setMinBeds(event.target.value)} placeholder="3" />
              </label>
              <label className={styles.searchWrap}>
                <span className={styles.searchLabel}>Min Baths</span>
                <input className={styles.textInput} value={minBaths} onChange={(event) => setMinBaths(event.target.value)} placeholder="2" />
              </label>
              <div className={styles.searchWrap}>
                <span className={styles.searchLabel}>Status</span>
                <div className={styles.statusPills}>
                  {(['all', 'available', 'pending', 'sold'] as const).map((value) => (
                    <button
                      key={value}
                      type="button"
                      className={filter === value ? styles.filterActive : styles.filterButton}
                      aria-pressed={filter === value}
                      onClick={() => setFilter(value)}
                    >
                      {value === 'all' ? 'All' : value.charAt(0).toUpperCase() + value.slice(1)}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          ) : null}

          <VirtualList
            items={filteredListings}
            getKey={(listing) => listing.id}
            estimateItemHeight={164}
            gap={10}
            className={styles.queueListViewport}
            emptyState={(
              <div className={styles.emptyState}>
                <div>
                  {listings.length
                    ? 'No inventory matches the current filters.'
                    : 'No inventory is loaded yet. Open the studio or save an MLS watch to populate this queue.'}
                </div>
                <div className={styles.rowActions}>
                  {listings.length && hasInventoryFilters ? (
                    <button
                      type="button"
                      className={styles.inlineGhostButton}
                      onClick={() => {
                        setSearch('');
                        setCityFilter('');
                        setMinBeds('');
                        setMinBaths('');
                        setMinPrice('');
                        setFilter('all');
                      }}
                    >
                      Clear filters
                    </button>
                  ) : (
                    <button
                      type="button"
                      className={styles.inlineGhostButton}
                      onClick={() => router.push('/workspace/studio')}
                    >
                      Open studio
                    </button>
                  )}
                </div>
              </div>
            )}
            renderItem={(listing) => {
                const isActive = (selectedListingDetail?.id ?? assistantListingId) === listing.id;
                return (
                  <article key={listing.id} className={`${styles.queueRow} ${isActive ? styles.queueRowActive : ''}`}>
                    <button type="button" className={styles.rowShell} onClick={() => setAssistantListingId(listing.id)}>
                      <div className={styles.rowHeader}>
                        <div className={styles.rowTitleBlock}>
                          <h3 className={styles.rowTitle}>{listing.address}</h3>
                          <div className={styles.rowMeta}>{listing.city} · {listing.neighborhood} · {listing.property_type}</div>
                        </div>
                        <div className={styles.rowStatus}>
                          <ScoreBadge value={listing.status} variant={listing.status === 'sold' ? 'hot' : listing.status === 'pending' ? 'warm' : 'medium'} />
                        </div>
                      </div>
                      <div className={styles.rowFacts}>{formatCurrency(listing.price)} · {listing.beds} bd · {listing.baths} ba · {listing.sqft.toLocaleString()} sqft</div>
                      <div className={styles.rowPreview}>{listing.description || 'No listing summary saved yet.'}</div>
                    </button>
                    <div className={styles.rowActions}>
                      <Link href={`/listings/${listing.id}`} className={styles.inlineLink}>Open Listing</Link>
                      <button type="button" className={styles.inlineGhostButton} onClick={() => openStudioForListing(listing.id)}>Open Studio</button>
                    </div>
                  </article>
                );
              }}
          />
        </section>
      </>
    );
  }

  function renderOperationsCenter() {
    if (activeWorkspaceQueue === 'inventory') {
      return renderInventoryQueue();
    }

    if (activeWorkspaceQueue === 'opportunities') {
      return (
        <section className={styles.surfaceCard}>
          <div className={styles.panelHeaderCompact}>
            <div>
              <div className={styles.panelEyebrow}>Opportunities</div>
              <h2 className={styles.panelTitle}>Turn signals into work</h2>
            </div>
            <div className={styles.panelDescription}>{opportunities.length} active</div>
          </div>
          <div className={styles.queueList}>
            {opportunities.length ? opportunities.map((opportunity) => {
              const isActive = selectedOpportunity?.id === opportunity.id;
              return (
                <article key={opportunity.id} className={`${styles.queueRow} ${isActive ? styles.queueRowActive : ''}`}>
                  <button type="button" className={styles.rowShell} onClick={() => setSelectedOpportunityId(opportunity.id)}>
                    <div className={styles.rowHeader}>
                      <div className={styles.rowTitleBlock}>
                        <h3 className={styles.rowTitle}>{opportunity.title}</h3>
                        <div className={styles.rowMeta}>{selectedOpportunityListing?.address || `Listing ${opportunity.listing_id}`}</div>
                      </div>
                      <ScoreBadge value={opportunity.priority} variant={opportunity.priority} />
                    </div>
                    <div className={styles.rowPreview}>{opportunity.summary}</div>
                  </button>
                  <div className={styles.rowActions}>
                    <Link href={`/listings/${opportunity.listing_id}`} className={styles.inlineLink}>Open Listing</Link>
                    <button type="button" className={styles.inlineButton} onClick={() => createTaskFromOpportunity(opportunity)} disabled={opportunityBusyId === opportunity.id}>Create Task</button>
                    <button type="button" className={styles.inlineGhostButton} onClick={() => openStudioForListing(opportunity.listing_id)}>Open Studio</button>
                  </div>
                </article>
              );
            }) : <div className={styles.emptyState}>No opportunity signals are active right now.</div>}
          </div>
        </section>
      );
    }

    if (activeWorkspaceQueue === 'notifications') {
      return (
        <section className={styles.surfaceCard}>
          <div className={styles.panelHeaderCompact}>
            <div>
              <div className={styles.panelEyebrow}>Notifications</div>
              <h2 className={styles.panelTitle}>Resolve the active prompt queue</h2>
            </div>
            <div className={styles.panelDescription}>{notifications.length} active</div>
          </div>
          <div className={styles.queueList}>
            {notifications.length ? notifications.map((notification) => {
              const isActive = selectedNotification?.id === notification.id;
              return (
                <article key={notification.id} className={`${styles.queueRow} ${isActive ? styles.queueRowActive : ''}`}>
                  <button type="button" className={styles.rowShell} onClick={() => setSelectedNotificationId(notification.id)}>
                    <div className={styles.rowHeader}>
                      <div className={styles.rowTitleBlock}>
                        <h3 className={styles.rowTitle}>{notification.title}</h3>
                        <div className={styles.rowMeta}>{formatShortDateTime(notification.created_at)}</div>
                      </div>
                      <ScoreBadge value={notification.priority} variant={notification.priority} />
                    </div>
                    <div className={styles.rowPreview}>{notification.message}</div>
                  </button>
                  <div className={styles.rowActions}>
                    <button type="button" className={styles.inlineButton} onClick={() => openNotification(notification)} disabled={notificationBusyId === notification.id}>{notification.action_path ? 'Open' : notification.read ? 'Refresh' : 'Mark Read'}</button>
                    <button type="button" className={styles.inlineGhostButton} onClick={() => dismissNotification(notification)} disabled={notificationBusyId === notification.id}>Dismiss</button>
                  </div>
                </article>
              );
            }) : <div className={styles.emptyState}>No notifications are waiting on you.</div>}
          </div>
        </section>
      );
    }

    if (activeWorkspaceQueue === 'task_radar') {
      return (
        <section className={styles.surfaceCard}>
          <div className={styles.panelHeaderCompact}>
            <div>
              <div className={styles.panelEyebrow}>Task Radar</div>
              <h2 className={styles.panelTitle}>Due-today operational work</h2>
            </div>
            <div className={styles.panelDescription}>{dashboard.due_today_tasks.length} due today</div>
          </div>
          <div className={styles.queueList}>
            {dashboard.due_today_tasks.length ? dashboard.due_today_tasks.map((task) => {
              const isActive = selectedTask?.id === task.id;
              return (
                <article key={task.id} className={`${styles.queueRow} ${isActive ? styles.queueRowActive : ''}`}>
                  <button type="button" className={styles.rowShell} onClick={() => setSelectedTaskId(task.id)}>
                    <div className={styles.rowHeader}>
                      <div className={styles.rowTitleBlock}>
                        <h3 className={styles.rowTitle}>{task.title}</h3>
                        <div className={styles.rowMeta}>{formatDueLabel(task.due_date)} · {task.related_entity_type}</div>
                      </div>
                      <ScoreBadge value={task.priority} variant={task.priority} />
                    </div>
                    <div className={styles.rowPreview}>{task.notes || task.origin_title || 'No notes saved for this task.'}</div>
                  </button>
                  <div className={styles.rowActions}>
                    <Link href={taskPath(task)} className={styles.inlineLink}>Open Record</Link>
                    <button type="button" className={styles.inlineGhostButton} onClick={() => saveTask(task)} disabled={opportunityBusyId === `task-save-${task.id}`}>Save</button>
                    <button type="button" className={styles.inlineButton} onClick={() => completeTask(task)} disabled={opportunityBusyId === `task-done-${task.id}`}>Done</button>
                  </div>
                </article>
              );
            }) : <div className={styles.emptyState}>No due-today tasks are active right now.</div>}
          </div>
        </section>
      );
    }

    if (activeWorkspaceQueue === 'at_risk') {
      return (
        <section className={styles.surfaceCard}>
          <div className={styles.panelHeaderCompact}>
            <div>
              <div className={styles.panelEyebrow}>At-Risk Deals</div>
              <h2 className={styles.panelTitle}>Recovery work that needs intervention</h2>
            </div>
            <div className={styles.panelDescription}>{dashboard.at_risk_deals.length} flagged</div>
          </div>
          <div className={styles.queueList}>
            {dashboard.at_risk_deals.length ? dashboard.at_risk_deals.map((deal) => {
              const isActive = selectedDeal?.id === deal.id;
              return (
                <article key={deal.id} className={`${styles.queueRow} ${isActive ? styles.queueRowActive : ''}`}>
                  <button type="button" className={styles.rowShell} onClick={() => setSelectedDealId(deal.id)}>
                    <div className={styles.rowHeader}>
                      <div className={styles.rowTitleBlock}>
                        <h3 className={styles.rowTitle}>{deal.client_name || deal.title}</h3>
                        <div className={styles.rowMeta}>{sentenceCase(deal.stage)} · {deal.days_in_stage} days in stage</div>
                      </div>
                      <ScoreBadge value={deal.confidence_label || 'watch'} variant={deal.at_risk ? 'low' : 'medium'} />
                    </div>
                    <div className={styles.rowPreview}>{deal.next_action || 'No next action logged yet.'}</div>
                  </button>
                  <div className={styles.rowActions}>
                    <Link href={dealPath(deal)} className={styles.inlineLink}>Open Deal</Link>
                    <button type="button" className={styles.inlineButton} onClick={() => createRecoveryTaskFromDeal(deal)} disabled={opportunityBusyId === `deal-${deal.id}`}>Recovery Task</button>
                  </div>
                </article>
              );
            }) : <div className={styles.emptyState}>No at-risk deals are flagged right now.</div>}
          </div>
        </section>
      );
    }

    return (
      <section className={styles.surfaceCard}>
        <div className={styles.panelHeaderCompact}>
          <div>
            <div className={styles.panelEyebrow}>History</div>
            <h2 className={styles.panelTitle}>Recently generated and saved work</h2>
          </div>
          <div className={styles.panelDescription}>{filteredHistoryItems.length} visible</div>
        </div>
        <div className={styles.historyControls}>
          <label className={styles.searchWrap}>
            <span className={styles.searchLabel}>Search history</span>
            <input className={styles.textInput} value={historySearch} onChange={(event) => setHistorySearch(event.target.value)} placeholder="Ocean, Jamie, ADU, condo" />
          </label>
          <div className={styles.statusPills}>
            {(['all', 'listing', 'lead', 'investment'] as const).map((value) => (
              <button key={value} type="button" className={historyFilter === value ? styles.filterActive : styles.filterButton} onClick={() => setHistoryFilter(value)}>
                {value === 'all' ? 'All' : value.charAt(0).toUpperCase() + value.slice(1)}
              </button>
            ))}
          </div>
        </div>
        <div className={styles.queueList}>
          {filteredHistoryItems.length ? filteredHistoryItems.map((item) => {
            const isActive = selectedHistory?.key === item.key;
            return (
              <article key={item.key} className={`${styles.queueRow} ${isActive ? styles.queueRowActive : ''}`}>
                <button type="button" className={styles.rowShell} onClick={() => setSelectedHistoryKey(item.key)}>
                  <div className={styles.rowHeader}>
                    <div className={styles.rowTitleBlock}>
                  <h3 className={styles.rowTitle}>{historyPrimaryText(item.entry, locale)}</h3>
                      <div className={styles.rowMeta}>{formatShortDateTime(item.entry.created_at)}</div>
                    </div>
                    <span className={styles.historyKind}>{item.entry.kind}</span>
                  </div>
                  <div className={styles.rowPreview}>{historySecondaryText(item.entry)}</div>
                </button>
              </article>
            );
          }) : <div className={styles.emptyState}>{historyFilter === 'all' ? 'No saved workspace history matches the current search.' : `No ${historyFilter} history matches the current filters.`}</div>}
        </div>
      </section>
    );
  }

  function renderOperationsDetail() {
    if (activeWorkspaceQueue === 'inventory') {
      return (
          <section className={styles.surfaceCard}>
            <div className={styles.panelHeaderCompact}>
              <div>
                <div className={styles.panelEyebrow}>Selected listing</div>
                <h2 className={styles.panelTitle}>{selectedListingDetail?.address || 'Select a listing'}</h2>
              </div>
              <div className={styles.panelDescription}>{selectedListingDetail ? formatCurrency(selectedListingDetail.price) : 'No listing selected'}</div>
            </div>
            {selectedListingDetail ? (
              <>
                <div className={styles.detailFactGrid}>
                  <div className={styles.factCard}>
                    <span className={styles.factLabel}>Location</span>
                    <strong>{selectedListingDetail.city}</strong>
                    <div className={styles.watchMeta}>{selectedListingDetail.neighborhood}</div>
                  </div>
                  <div className={styles.factCard}>
                    <span className={styles.factLabel}>Specs</span>
                    <strong>{selectedListingDetail.property_type}</strong>
                    <div className={styles.watchMeta}>
                      {selectedListingDetail.beds} bd · {selectedListingDetail.baths} ba · {selectedListingDetail.views} views
                    </div>
                  </div>
                </div>
                <p className={styles.detailBody}>{selectedListingDetail.description || 'No listing summary saved yet.'}</p>
                <div className={styles.detailActions}>
                  <Link href={`/listings/${selectedListingDetail.id}`} className={styles.inlineLink}>Open Listing</Link>
                  <button type="button" className={styles.inlineButton} onClick={preloadSelectedListing}>Open Studio</button>
                  <button type="button" className={styles.inlineGhostButton} onClick={() => launchAssistant('Review this listing and suggest the next best action.')}>Ask Assistant</button>
                </div>
                <div className={styles.sideList}>
                {listingRelatedLeads.length ? listingRelatedLeads.map((lead) => (
                  <article key={lead.id} className={styles.miniCard}>
                    <div className={styles.miniCardHeader}>
                      <div className={styles.rowTitleBlock}>
                        <div className={styles.supportSectionTitle}>Related lead</div>
                        <div className={styles.rowTitle}>{lead.name}</div>
                      </div>
                      <ScoreBadge value={lead.heat_score} variant={lead.heat_score} />
                    </div>
                    <div className={styles.rowMeta}>{lead.property_address || lead.source}</div>
                    <div className={styles.rowPreview}>{lead.next_best_action || lead.ai_summary || 'No next action saved yet.'}</div>
                  </article>
                )) : (
                  <div className={styles.emptyState}>No contacts are tied to this listing yet.</div>
                )}
              </div>
              <div className={styles.supportSection}>
                <div className={styles.panelHeaderCompact}>
                  <div>
                    <div className={styles.panelEyebrow}>AI recommendation</div>
                    <h2 className={styles.panelTitle}>Next move</h2>
                  </div>
                  <div className={styles.panelDescription}>{listingRecommendations.length ? '1 suggestion' : 'Clear'}</div>
                </div>
                <div className={styles.sideList}>
                  {listingRecommendations.length ? listingRecommendations.map((recommendation) => (
                    <article key={recommendation.id} className={styles.miniCard}>
                      <div className={styles.miniCardHeader}>
                        <div className={styles.rowTitleBlock}>
                          <div className={styles.supportSectionTitle}>AI recommendation</div>
                          <div className={styles.rowTitle}>{recommendation.title}</div>
                        </div>
                        <ScoreBadge value={recommendation.priority} variant={recommendation.priority} />
                      </div>
                      <div className={styles.rowPreview}>{recommendation.reason}</div>
                      <div className={styles.rowMeta}>{recommendation.entity_label || recommendation.related_entity_type || 'general'}</div>
                      <div className={styles.miniCardActions}>
                        {recommendation.action_path ? (
                          <Link href={recommendation.action_path} className={styles.inlineLink}>
                            {recommendation.cta_label ?? 'Open'}
                          </Link>
                        ) : (
                          <button
                            type="button"
                            className={styles.inlineLink}
                            onClick={() => launchAssistant(recommendation.title)}
                            disabled={recommendationBusyId === recommendation.id}
                          >
                            {recommendation.cta_label ?? 'Open'}
                          </button>
                        )}
                        <button
                          type="button"
                          className={styles.inlineGhostButton}
                          onClick={() => updateRecommendationState(recommendation, 'snoozed')}
                          disabled={recommendationBusyId === recommendation.id}
                        >
                          Snooze
                        </button>
                        <button
                          type="button"
                          className={styles.inlineButton}
                          onClick={() => updateRecommendationState(recommendation, 'done')}
                          disabled={recommendationBusyId === recommendation.id}
                        >
                          Done
                        </button>
                      </div>
                    </article>
                  )) : <div className={styles.emptyState}>No recommendations are tied to this listing right now.</div>}
                </div>
              </div>
            </>
            ) : <div className={styles.emptyState}>Pick a listing from the queue to see context and next actions.</div>}
          </section>
      );
    }

    if (activeWorkspaceQueue === 'opportunities') {
      return (
        <section className={styles.surfaceCard}>
          <div className={styles.panelHeaderCompact}>
            <div>
              <div className={styles.panelEyebrow}>Opportunity detail</div>
              <h2 className={styles.panelTitle}>{selectedOpportunity?.title || 'Select an opportunity'}</h2>
            </div>
            <div className={styles.panelDescription}>
              {selectedOpportunity ? sentenceCase(selectedOpportunity.severity || selectedOpportunity.priority || 'No severity') : 'No selection'}
            </div>
          </div>
          {selectedOpportunity ? (
            <>
              <p className={styles.detailBody}>{selectedOpportunity.summary}</p>
              <div className={styles.detailActions}>
                <Link href={`/listings/${selectedOpportunity.listing_id}`} className={styles.inlineLink}>Open Listing</Link>
                <button type="button" className={styles.inlineButton} onClick={() => createTaskFromOpportunity(selectedOpportunity)} disabled={opportunityBusyId === selectedOpportunity.id}>Create Task</button>
                <button type="button" className={styles.inlineGhostButton} onClick={() => openStudioForListing(selectedOpportunity.listing_id)}>Open Studio</button>
              </div>
            </>
          ) : <div className={styles.emptyState}>Choose an opportunity from the queue to see the recovery actions.</div>}
        </section>
      );
    }

    if (activeWorkspaceQueue === 'notifications') {
      return (
        <section className={styles.surfaceCard}>
          <div className={styles.panelHeaderCompact}>
            <div>
              <div className={styles.panelEyebrow}>Notification detail</div>
              <h2 className={styles.panelTitle}>{selectedNotification?.title || 'Select a notification'}</h2>
            </div>
            <div className={styles.panelDescription}>{selectedNotification ? formatShortDateTime(selectedNotification.created_at) : 'No selection'}</div>
          </div>
          {selectedNotification ? (
            <>
              <p className={styles.detailBody}>{selectedNotification.message}</p>
              <div className={styles.detailActions}>
                <button type="button" className={styles.inlineButton} onClick={() => openNotification(selectedNotification)} disabled={notificationBusyId === selectedNotification.id}>{selectedNotification.action_path ? 'Open Record' : selectedNotification.read ? 'Refresh' : 'Mark Read'}</button>
                <button type="button" className={styles.inlineGhostButton} onClick={() => dismissNotification(selectedNotification)} disabled={notificationBusyId === selectedNotification.id}>Dismiss</button>
              </div>
            </>
          ) : <div className={styles.emptyState}>Choose a notification to inspect the detail and next action.</div>}
        </section>
      );
    }

    if (activeWorkspaceQueue === 'task_radar') {
      return (
        <section className={styles.surfaceCard}>
          <div className={styles.panelHeaderCompact}>
            <div>
              <div className={styles.panelEyebrow}>Task detail</div>
              <h2 className={styles.panelTitle}>{selectedTask?.title || 'Select a task'}</h2>
            </div>
            <div className={styles.panelDescription}>{selectedTask ? formatDueLabel(selectedTask.due_date) : 'No selection'}</div>
          </div>
          {selectedTask ? (
            <div className={styles.formStack}>
              <label className={styles.searchWrap}>
                <span className={styles.searchLabel}>Due</span>
                <input type="datetime-local" className={styles.textInput} value={taskDrafts[selectedTask.id]?.due_date ?? ''} onChange={(event) => setTaskDrafts((current) => ({ ...current, [selectedTask.id]: { due_date: event.target.value, priority: current[selectedTask.id]?.priority ?? selectedTask.priority } }))} />
              </label>
              <label className={styles.searchWrap}>
                <span className={styles.searchLabel}>Priority</span>
                <select className={styles.textInput} value={taskDrafts[selectedTask.id]?.priority ?? selectedTask.priority} onChange={(event) => setTaskDrafts((current) => ({ ...current, [selectedTask.id]: { due_date: current[selectedTask.id]?.due_date ?? toDateTimeLocal(selectedTask.due_date), priority: event.target.value as TaskItem['priority'] } }))}>
                  <option value="low">low</option>
                  <option value="medium">medium</option>
                  <option value="high">high</option>
                </select>
              </label>
              <p className={styles.detailBody}>{selectedTask.notes || 'No notes saved for this task.'}</p>
              <div className={styles.detailActions}>
                <Link href={taskPath(selectedTask)} className={styles.inlineLink}>Open Related Record</Link>
                <button type="button" className={styles.inlineGhostButton} onClick={() => saveTask(selectedTask)} disabled={opportunityBusyId === `task-save-${selectedTask.id}`}>Save</button>
                <button type="button" className={styles.inlineButton} onClick={() => completeTask(selectedTask)} disabled={opportunityBusyId === `task-done-${selectedTask.id}`}>Done</button>
              </div>
            </div>
          ) : <div className={styles.emptyState}>Select a task to edit timing and save follow-through.</div>}
        </section>
      );
    }

    if (activeWorkspaceQueue === 'at_risk') {
      return (
        <section className={styles.surfaceCard}>
          <div className={styles.panelHeaderCompact}>
            <div>
              <div className={styles.panelEyebrow}>Deal detail</div>
              <h2 className={styles.panelTitle}>{selectedDeal?.client_name || selectedDeal?.title || 'Select a deal'}</h2>
            </div>
            <div className={styles.panelDescription}>{selectedDeal ? formatCurrency(selectedDeal.deal_value) : 'No selection'}</div>
          </div>
          {selectedDeal ? (
            <>
              <div className={styles.detailFactGrid}>
                <div className={styles.factCard}><span className={styles.factLabel}>Stage</span><strong>{sentenceCase(selectedDeal.stage)}</strong></div>
                <div className={styles.factCard}><span className={styles.factLabel}>Confidence</span><strong>{selectedDeal.confidence_label || 'Watch'}</strong></div>
                <div className={styles.factCard}><span className={styles.factLabel}>Days in stage</span><strong>{selectedDeal.days_in_stage}</strong></div>
                <div className={styles.factCard}><span className={styles.factLabel}>Value</span><strong>{formatCurrency(selectedDeal.deal_value)}</strong></div>
              </div>
              <p className={styles.detailBody}>{selectedDeal.next_action || 'No next action logged yet.'}</p>
              <div className={styles.detailActions}>
                <Link href={dealPath(selectedDeal)} className={styles.inlineLink}>Open Deal</Link>
                <button type="button" className={styles.inlineButton} onClick={() => createRecoveryTaskFromDeal(selectedDeal)} disabled={opportunityBusyId === `deal-${selectedDeal.id}`}>Create Recovery Task</button>
              </div>
            </>
          ) : <div className={styles.emptyState}>Select an at-risk deal to plan the recovery move.</div>}
        </section>
      );
    }

    return (
      <section className={styles.surfaceCard}>
        <div className={styles.panelHeaderCompact}>
          <div>
            <div className={styles.panelEyebrow}>History detail</div>
        <h2 className={styles.panelTitle}>{selectedHistory ? historyPrimaryText(selectedHistory.entry, locale) : 'Select a history item'}</h2>
          </div>
          <div className={styles.panelDescription}>{selectedHistory ? formatShortDateTime(selectedHistory.entry.created_at) : 'No selection'}</div>
        </div>
        {selectedHistory ? (
          <>
            <p className={styles.detailBody}>{historySecondaryText(selectedHistory.entry)}</p>
            <pre className={styles.preBlock}>{historyOutputPreview(selectedHistory.entry)}</pre>
          </>
        ) : <div className={styles.emptyState}>Select a history item to inspect the stored output.</div>}
      </section>
    );
  }

  function renderStudioLayout() {
    return (
      <section className={styles.studioLayout}>
        <div className={styles.studioRail}>
          <section className={styles.surfaceCard}>
            <div className={styles.panelHeaderCompact}>
              <div>
                <div className={styles.panelEyebrow}>Context</div>
                <h2 className={styles.panelTitle}>Load listing context</h2>
              </div>
              <div className={styles.panelDescription}>{assistantListingId ? 'listing aware' : 'workspace context'}</div>
            </div>
            <div className={styles.formStack}>
              <label className={styles.searchWrap}>
                <span className={styles.searchLabel}>Listing</span>
                <select className={styles.textInput} value={assistantListingId ?? ''} onChange={(event) => setAssistantListingId(event.target.value ? Number(event.target.value) : null)}>
                  {(filteredListings.length > 0 ? filteredListings : listings).map((listing) => (
                    <option key={listing.id} value={listing.id}>{listing.address} | {listing.city}</option>
                  ))}
                </select>
              </label>
              <div className={styles.miniCard}>
                <div className={styles.rowTitle}>{selectedListingDetail?.address || 'Select a listing to prefill Studio'}</div>
                <div className={styles.rowMeta}>{selectedListingDetail ? `${selectedListingDetail.city} · ${selectedListingDetail.neighborhood}` : 'Assistant workflows can also preload this context.'}</div>
              </div>
              <div className={styles.detailActions}>
                <button type="button" className={styles.inlineButton} onClick={preloadSelectedListing}>Load Listing</button>
                <button type="button" className={styles.inlineGhostButton} onClick={() => launchAssistant('Open Workspace Studio and prepare listing copy for this property.')}>Ask Assistant</button>
              </div>
            </div>
          </section>

          <section className={styles.surfaceCard}>
            <div className={styles.panelHeaderCompact}>
              <div>
                <div className={styles.panelEyebrow}>Saved kit</div>
                <h2 className={styles.panelTitle}>Reusable listing assets</h2>
              </div>
              <div className={styles.panelDescription}>{selectedListingDetail?.generated_assets.length ?? 0} saved</div>
            </div>
            <div className={styles.sideList}>
              {selectedListingDetail?.generated_assets.length ? selectedListingDetail.generated_assets.map((message) => (
                <GeneratedMessageCard key={message.id} message={message} onAction={() => copyGeneratedMessage(message)} />
              )) : <div className={styles.emptyState}>Load a listing with saved assets to reuse its listing kit here.</div>}
            </div>
          </section>
        </div>

        <div className={styles.studioMain}>
          <section className={styles.surfaceCard}>
            <div className={styles.panelHeaderCompact}>
              <div>
                <div className={styles.panelEyebrow}>Studio production</div>
                <h2 className={styles.panelTitle}>Build listing copy without leaving the workspace</h2>
              </div>
              <div className={styles.panelDescription}>{studioFiles.length} photos loaded</div>
            </div>
            <div className={styles.studioFields}>
              <input className={styles.textInput} value={studioForm.address} onChange={(event) => setStudioForm((current) => ({ ...current, address: event.target.value }))} placeholder="Property address" />
              <input className={styles.textInput} value={studioForm.city} onChange={(event) => setStudioForm((current) => ({ ...current, city: event.target.value }))} placeholder="City" />
              <input className={styles.textInput} value={studioForm.neighborhood} onChange={(event) => setStudioForm((current) => ({ ...current, neighborhood: event.target.value }))} placeholder="Neighborhood" />
              <input className={styles.textInput} value={studioForm.price} onChange={(event) => setStudioForm((current) => ({ ...current, price: event.target.value }))} placeholder="List price" />
              <input className={styles.textInput} value={studioForm.property_type} onChange={(event) => setStudioForm((current) => ({ ...current, property_type: event.target.value }))} placeholder="Property type" />
              <input className={styles.textInput} value={studioForm.hoa_information} onChange={(event) => setStudioForm((current) => ({ ...current, hoa_information: event.target.value }))} placeholder="HOA information" />
              <input className={styles.textInput} value={studioForm.bedrooms} onChange={(event) => setStudioForm((current) => ({ ...current, bedrooms: event.target.value }))} placeholder="Verified bedrooms" />
              <input className={styles.textInput} value={studioForm.bathrooms} onChange={(event) => setStudioForm((current) => ({ ...current, bathrooms: event.target.value }))} placeholder="Verified bathrooms" />
              <input className={styles.textInput} value={studioForm.square_feet} onChange={(event) => setStudioForm((current) => ({ ...current, square_feet: event.target.value }))} placeholder="Verified square feet" />
              <input className={styles.textInput} value={studioForm.lot_size_sqft} onChange={(event) => setStudioForm((current) => ({ ...current, lot_size_sqft: event.target.value }))} placeholder="Lot size sqft" />
            </div>
            <textarea className={styles.studioTextarea} value={studioForm.broker_notes} onChange={(event) => setStudioForm((current) => ({ ...current, broker_notes: event.target.value }))} placeholder="Broker notes: upgrades, lot details, views, parking, outdoor spaces, staging cues, school or location notes that need verification." />
            <input type="file" multiple accept="image/*" className={styles.fileInput} onChange={(event) => setStudioFiles(Array.from(event.target.files ?? []))} />
            <div className={styles.filePreviewRow}>
              {studioFiles.map((file) => (
                <span key={`${file.name}-${file.size}`} className={styles.fileChip}>{file.name}</span>
              ))}
            </div>
            <div className={styles.detailActions}>
              <button type="button" className={styles.primaryButton} onClick={handleDraftGenerate} disabled={studioLoading}>{studioLoading ? 'Generating...' : 'Generate Draft'}</button>
              <button type="button" className={styles.secondaryButton} onClick={handleDraftCommit} disabled={!studioDraft || studioSaving}>{studioSaving ? 'Saving...' : 'Save to Inventory'}</button>
            </div>
          </section>
        </div>

        <div className={styles.studioPreviewRail}>
          <section className={styles.surfaceCard}>
            <div className={styles.panelHeaderCompact}>
              <div>
                <div className={styles.panelEyebrow}>Preview</div>
                <h2 className={styles.panelTitle}>Generated output</h2>
              </div>
              <div className={styles.panelDescription}>{studioDraft ? 'Ready for review' : 'Awaiting generation'}</div>
            </div>
            {studioDraft ? (
              <div className={styles.previewStack}>
                <div className={styles.studioHeadline}>{studioDraft.headline}</div>
                <div className={styles.detailFactGrid}>
                  <div className={styles.factCard}><span className={styles.factLabel}>Beds</span><strong>{studioDraft.facts.bedrooms ?? 'Verify'}</strong></div>
                  <div className={styles.factCard}><span className={styles.factLabel}>Baths</span><strong>{studioDraft.facts.bathrooms ?? 'Verify'}</strong></div>
                  <div className={styles.factCard}><span className={styles.factLabel}>Sqft</span><strong>{studioDraft.facts.square_feet?.toLocaleString() ?? 'Verify'}</strong></div>
                  <div className={styles.factCard}><span className={styles.factLabel}>Lot</span><strong>{studioDraft.facts.lot_size_sqft?.toLocaleString() ?? 'Verify'}</strong></div>
                </div>
                {studioDraft.image_urls.length ? (
                  <div className={styles.previewGallery}>
                    {studioDraft.image_urls.map((url) => (
                      <div key={url} className={styles.previewTile} style={{ backgroundImage: `linear-gradient(180deg, rgba(255,255,255,0.06), transparent 30%), url(${url})` }} />
                    ))}
                  </div>
                ) : null}
                <p className={styles.detailBody}>{studioDraft.facts.confidence_summary}</p>
                <div className={styles.copyBlock}><span>MLS</span><p>{studioDraft.mls_description}</p></div>
                <div className={styles.copyBlock}><span>Zillow</span><p>{studioDraft.zillow_description}</p></div>
                <div className={styles.copyBlock}><span>Redfin</span><p>{studioDraft.redfin_description}</p></div>
                <div className={styles.checklist}>
                  {studioDraft.verification_checklist.map((item) => (
                    <div key={item} className={styles.checkItem}>{item}</div>
                  ))}
                </div>
              </div>
            ) : <div className={styles.emptyState}>Upload listing photos and broker notes to generate a reviewable MLS, Zillow, and Redfin draft.</div>}
          </section>
        </div>
      </section>
    );
  }

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />

      <section className={styles.topBar}>
        <div className={styles.titleBlock}>
          <div className={styles.eyebrow}>Workspace</div>
          <h1 className={styles.title}>Workspace</h1>
          <p className={styles.subtitle}>Work inventory, signals, and recovery tasks here. Open Studio only when you need to produce listing assets.</p>
        </div>
        <div className={styles.toolbarActions}>
          <Link href="/workspace/studio" className={styles.secondaryLink}>Open Studio</Link>
          <Link href="/dashboard" className={styles.secondaryLink}>Open Dashboard</Link>
        </div>
      </section>

      <section className={styles.summaryRow}>
        {summary.map((item) => (
          <article key={item.label} className={styles.summaryCard}>
            <span className={styles.summaryLabel}>{item.label}</span>
            <strong className={styles.summaryValue}>{item.value}</strong>
            <span className={styles.summaryDetail}>{item.detail}</span>
          </article>
        ))}
      </section>

      <section className={styles.operationsLayout}>
        <aside className={styles.navRail}>
          <section className={styles.surfaceCard}>
            <div className={styles.panelHeaderCompact}>
              <div>
                <div className={styles.panelEyebrow}>Queue</div>
                <h2 className={styles.panelTitle}>Choose a queue</h2>
              </div>
            </div>
            <div className={styles.navList}>
              {operationsQueues.map((queue) => (
                <button key={queue.id} type="button" className={`${styles.navButton} ${activeWorkspaceQueue === queue.id ? styles.navButtonActive : ''}`} aria-pressed={activeWorkspaceQueue === queue.id} onClick={() => setActiveWorkspaceQueue(queue.id)}>
                  <div className={styles.navCopy}>
                    <span className={styles.navLabel}>{queue.label}</span>
                    <span className={styles.navHint}>{queue.hint}</span>
                  </div>
                  <span className={styles.navCount}>{queueCounts[queue.id]}</span>
                </button>
              ))}
            </div>
          </section>

          <div className={styles.utilityStack}>
            <section className={styles.surfaceCard}>
              <div className={styles.panelHeaderCompact}>
                <div>
                  <div className={styles.panelEyebrow}>Support</div>
                  <h2 className={styles.panelTitle}>Views and tools</h2>
                  <p className={styles.panelDescription}>Keep only the most useful shortcuts here. Everything else should stay in the main queue lanes.</p>
                </div>
                <div className={styles.panelHeaderActions}>
                  <Link href="/workspace/studio" className={styles.inlineLink}>Studio</Link>
                  <Link href="/mls" className={styles.inlineLink}>MLS</Link>
                </div>
              </div>

              <div className={styles.supportSection}>
                <div className={styles.supportSectionHeader}>
                  <div className={styles.supportSectionTitle}>Saved views</div>
                  <span className={styles.rowMeta}>{savedViews.length} saved</span>
                </div>
                <div className={styles.savedViewComposer}>
                  <input className={styles.textInput} value={savedViewName} onChange={(event) => setSavedViewName(event.target.value)} placeholder="Luxury westside" />
                  <button type="button" className={styles.secondaryButton} onClick={saveCurrentView}>Save View</button>
                </div>
                <div className={styles.sideList}>
                  {savedViews.length ? savedViews.slice(0, 2).map((view) => (
                    <article key={view.id} className={styles.miniCard}>
                      <div className={styles.miniCardHeader}>
                        <div className={styles.rowTitle}>{view.name}</div>
                        <div className={styles.rowMeta}>{formatShortDateTime(view.created_at)}</div>
                      </div>
                      <div className={styles.miniCardActions}>
                        <button type="button" className={styles.inlineGhostButton} onClick={() => applySavedView(view)}>Apply</button>
                        <button type="button" className={styles.inlineGhostButton} onClick={() => deleteSavedView(view.id)}>Delete</button>
                      </div>
                    </article>
                  )) : <div className={styles.emptyState}>Saved inventory views will appear here.</div>}
                </div>
              </div>

              <div className={styles.supportDivider} />

              <div className={styles.supportSection}>
                <div className={styles.supportSectionHeader}>
                  <div className={styles.supportSectionTitle}>Quick tools</div>
                  <span className={styles.rowMeta}>Secondary</span>
                </div>
                <article className={styles.miniCard}>
                  <div className={styles.miniCardHeader}>
                    <div className={styles.rowTitle}>Studio runs separately</div>
                    <div className={styles.rowMeta}>Focused workflow</div>
                  </div>
                  <div className={styles.watchMeta}>Use the dedicated listing lab for uploads, AI draft generation, and final copy review.</div>
                </article>
                {dashboard.mls_watch_summaries.length ? (
                  dashboard.mls_watch_summaries.slice(0, 1).map((watch) => (
                    <article key={watch.id} className={styles.miniCard}>
                      <div className={styles.miniCardHeader}>
                        <div className={styles.rowTitle}>{watch.name}</div>
                        <div className={styles.rowMeta}>{watch.result_count} listings</div>
                      </div>
                      <div className={styles.watchMeta}>Cache {watch.cache_status ?? 'empty'} · {watch.high_fit_count} high-fit matches</div>
                      <div className={styles.miniCardActions}>
                        <button type="button" className={styles.inlineGhostButton} onClick={() => refreshWatch(watch.id)} disabled={watchBusyId === watch.id}>Refresh</button>
                        <button type="button" className={styles.inlineGhostButton} onClick={() => updateWatchStatus(watch.id, watch.watch_status === 'paused' ? 'active' : 'paused')} disabled={watchBusyId === watch.id}>{watch.watch_status === 'paused' ? 'Resume' : 'Pause'}</button>
                      </div>
                    </article>
                  ))
                ) : <div className={styles.emptyState}>Save MLS searches to activate watchboard.</div>}
              </div>
            </section>
          </div>
        </aside>

        <div className={styles.centerColumn}>{renderOperationsCenter()}</div>
        <aside className={styles.contextRail}>{renderOperationsDetail()}</aside>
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

function historyPrimaryText(entry: HistoryEntry, locale: string) {
  if (entry.kind === 'listing') {
    return stringValue(entry.input.address) || stringValue(entry.input.city) || 'Listing draft generated';
  }
  if (entry.kind === 'lead') {
    return stringValue(entry.input.lead_name) || stringValue(entry.input.email) || 'Lead reply generated';
  }
  if (entry.kind === 'investment') {
    const propertyPrice = numericValue(entry.input.property_price);
    if (propertyPrice != null) {
      return formatCurrencyValue(propertyPrice, locale);
    }
    return stringValue(entry.input.address) || 'Investment analysis generated';
  }
  return 'Saved history entry';
}

function historySecondaryText(entry: HistoryEntry) {
  if (entry.kind === 'listing') {
    return [stringValue(entry.input.neighborhood), stringValue(entry.input.property_type)].filter(Boolean).join(' · ') || 'Listing copy and channel outputs saved.';
  }
  if (entry.kind === 'lead') {
    return stringValue(entry.input.question) || stringValue(entry.output?.reply) || 'Lead follow-up draft stored.';
  }
  if (entry.kind === 'investment') {
    return stringValue(entry.output?.summary) || stringValue(entry.output?.analysis) || 'Investment underwriting snapshot stored.';
  }
  return 'History entry saved.';
}

function historyOutputPreview(entry: HistoryEntry) {
  try {
    return JSON.stringify(entry.output ?? entry.input, null, 2);
  } catch {
    return 'Structured output unavailable.';
  }
}

function stringValue(value: unknown) {
  return typeof value === 'string' && value.trim() ? value.trim() : '';
}

function numericValue(value: unknown) {
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

function formatShortDateTime(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return 'Invalid date';
  }
  return date.toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
}

function formatDueLabel(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return 'No due date';
  }
  return date.toLocaleString([], { weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
}

function sentenceCase(value: string) {
  return value.replace(/_/g, ' ').replace(/\b\w/g, (match) => match.toUpperCase());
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
