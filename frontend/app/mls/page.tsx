'use client';

import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';

import ListingDetail from '@/components/mls/ListingDetail';
import ListingFilters from '@/components/mls/ListingFilters';
import ListingGrid from '@/components/mls/ListingGrid';
import ScoreBadge from '@/components/ui/ScoreBadge';
import ToastStack from '@/components/ui/ToastStack';
import { useMlsListings, type MlsFiltersState } from '@/hooks/useMlsListings';
import { useToastStack } from '@/hooks/useToastStack';
import { fetchJson, sendJson } from '@/lib/api';
import type { LeadSummary, MlsWatchEvent, SavedView } from '@/types/dashboard';
import type { MlsListing, MlsTrackedOpportunity } from '@/types/mls';

import styles from './page.module.css';

const PAGE_SIZE = 12;

const initialFilters: MlsFiltersState = {
  q: '',
  city: '',
  minprice: '',
  maxprice: '',
  minbeds: '',
  minbaths: '',
  type: '',
  status: '',
  limit: PAGE_SIZE,
  offset: 0,
};

export default function MlsPage() {
  const [filters, setFilters] = useState<MlsFiltersState>(initialFilters);
  const [selectedListing, setSelectedListing] = useState<MlsListing | null>(null);
  const [leads, setLeads] = useState<LeadSummary[]>([]);
  const [trackedOpportunities, setTrackedOpportunities] = useState<MlsTrackedOpportunity[]>([]);
  const [savedViews, setSavedViews] = useState<SavedView[]>([]);
  const [watchHistory, setWatchHistory] = useState<MlsWatchEvent[]>([]);
  const [selectedLeadId, setSelectedLeadId] = useState<string>('');
  const [savedViewName, setSavedViewName] = useState('');
  const [detailLoading, setDetailLoading] = useState(false);
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();
  const { listings, loading, error, totalCount } = useMlsListings(filters);

  const currentPage = useMemo(() => Math.floor(filters.offset / PAGE_SIZE) + 1, [filters.offset]);
  const totalPages = useMemo(() => Math.max(Math.ceil((totalCount || 0) / PAGE_SIZE), 1), [totalCount]);
  const selectedOpportunity = useMemo(
    () => trackedOpportunities.find((item) => item.mls_id === selectedListing?.mlsId),
    [selectedListing, trackedOpportunities],
  );

  useEffect(() => {
    Promise.all([
      fetchJson<LeadSummary[]>('/leads'),
      fetchJson<MlsTrackedOpportunity[]>('/mls/opportunities'),
      fetchJson<SavedView[]>('/workspace/views?route=mls'),
      fetchJson<MlsWatchEvent[]>('/mls/watches/history'),
    ])
      .then(([leadData, opportunityData, savedViewData, historyData]) => {
        setLeads(leadData);
        setTrackedOpportunities(opportunityData);
        setSavedViews(savedViewData);
        setWatchHistory(historyData);
      })
      .catch((supportError: Error) => notifyError(supportError.message));
  }, []);

  async function openDetail(mlsId: string) {
    setDetailLoading(true);
    try {
      const detail = await fetchJson<MlsListing>(`/mls/listings/${mlsId}`);
      setSelectedListing(detail);
    } catch (detailError) {
      notifyError(detailError instanceof Error ? detailError.message : 'Unable to load MLS listing detail.');
    } finally {
      setDetailLoading(false);
    }
  }

  async function createTaskFromMlsListing(listing: MlsListing) {
    try {
      await sendJson('/tasks', {
        title: `Review MLS listing ${listing.address?.full || listing.mlsId}`,
        due_date: new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
        priority: 'medium',
        status: 'open',
        related_entity_type: 'listing',
        notes: `External MLS review for ${listing.address?.full || listing.mlsId}`,
      });
      notifySuccess('Task created from MLS listing.');
    } catch (taskError) {
      notifyError(taskError instanceof Error ? taskError.message : 'Unable to create task from MLS listing.');
    }
  }

  async function refreshTrackedOpportunities() {
    const opportunityData = await fetchJson<MlsTrackedOpportunity[]>('/mls/opportunities');
    setTrackedOpportunities(opportunityData);
  }

  async function refreshSavedViews() {
    const savedViewData = await fetchJson<SavedView[]>('/workspace/views?route=mls');
    setSavedViews(savedViewData);
  }

  async function refreshWatchHistory() {
    const historyData = await fetchJson<MlsWatchEvent[]>('/mls/watches/history');
    setWatchHistory(historyData);
  }

  async function trackSelectedListing() {
    if (!selectedListing) return;
    try {
      const tracked = await sendJson<MlsTrackedOpportunity>('/mls/opportunities/track', {
        mls_id: selectedListing.mlsId,
        address: selectedListing.address?.full || selectedListing.mlsId,
        city: selectedListing.address?.city,
        state: selectedListing.address?.state,
        status: selectedListing.status,
        property_type: null,
        list_price: selectedListing.listPrice,
        bedrooms: selectedListing.bedrooms,
        bathrooms: selectedListing.bathrooms ? Math.round(selectedListing.bathrooms) : null,
        sqft: selectedListing.property?.area ?? null,
        photo: selectedListing.photos?.[0] ?? null,
        source_url: `https://api.simplyrets.com/properties/${selectedListing.mlsId}`,
        source_payload: selectedListing,
        lead_ids: selectedLeadId ? [Number(selectedLeadId)] : [],
      });
      await refreshTrackedOpportunities();
      notifySuccess(`Tracked MLS opportunity with ${tracked.score} score.`);
    } catch (trackError) {
      notifyError(trackError instanceof Error ? trackError.message : 'Unable to track MLS opportunity.');
    }
  }

  async function attachLeadToSelectedOpportunity() {
    if (!selectedOpportunity || !selectedLeadId) return;
    try {
      await sendJson<MlsTrackedOpportunity>(`/mls/opportunities/${selectedOpportunity.id}/attach-lead`, {
        lead_id: Number(selectedLeadId),
      });
      await refreshTrackedOpportunities();
      notifySuccess('Lead attached to tracked MLS opportunity.');
    } catch (attachError) {
      notifyError(attachError instanceof Error ? attachError.message : 'Unable to attach lead.');
    }
  }

  async function promoteSelectedOpportunity() {
    if (!selectedOpportunity) return;
    try {
      await sendJson(`/mls/opportunities/${selectedOpportunity.id}/promote`, {
        lead_id: selectedLeadId ? Number(selectedLeadId) : null,
        stage: 'lead',
        next_action: 'Review fit, reach out, and schedule discovery',
      });
      notifySuccess('Tracked MLS opportunity promoted to pipeline.');
    } catch (promoteError) {
      notifyError(promoteError instanceof Error ? promoteError.message : 'Unable to promote MLS opportunity.');
    }
  }

  async function saveCurrentView() {
    if (!savedViewName.trim()) {
      notifyError('Name the MLS search before saving it.');
      return;
    }
    try {
      await sendJson('/workspace/views', {
        name: savedViewName.trim(),
        route: 'mls',
        filters: {
          q: filters.q,
          city: filters.city,
          minprice: filters.minprice,
          maxprice: filters.maxprice,
          minbeds: filters.minbeds,
          minbaths: filters.minbaths,
          type: filters.type,
          status: filters.status,
        },
      });
      setSavedViewName('');
      await refreshSavedViews();
      await refreshAllWatches();
      notifySuccess('MLS search saved.');
    } catch (viewError) {
      notifyError(viewError instanceof Error ? viewError.message : 'Unable to save MLS search.');
    }
  }

  function applySavedView(view: SavedView) {
    setFilters((current) => ({
      ...current,
      q: view.filters.q || '',
      city: view.filters.city || '',
      minprice: view.filters.minprice || '',
      maxprice: view.filters.maxprice || '',
      minbeds: view.filters.minbeds || '',
      minbaths: view.filters.minbaths || '',
      type: view.filters.type || '',
      status: view.filters.status || '',
      offset: 0,
    }));
    notifySuccess(`Applied MLS search: ${view.name}`);
  }

  async function deleteSavedView(viewId: string) {
    try {
      await fetchJson(`/workspace/views/${viewId}`, { method: 'DELETE' });
      await refreshSavedViews();
      notifySuccess('MLS search removed.');
    } catch (viewError) {
      notifyError(viewError instanceof Error ? viewError.message : 'Unable to remove MLS search.');
    }
  }

  async function refreshWatch(viewId: string) {
    try {
      await sendJson(`/mls/watches/${viewId}/refresh`, {});
      await Promise.all([refreshSavedViews(), refreshWatchHistory()]);
      notifySuccess('MLS watch refreshed.');
    } catch (refreshError) {
      notifyError(refreshError instanceof Error ? refreshError.message : 'Unable to refresh watch.');
    }
  }

  async function refreshAllWatches() {
    try {
      await sendJson('/mls/watches/refresh', {});
      await Promise.all([refreshSavedViews(), refreshWatchHistory()]);
      notifySuccess('All MLS watches refreshed.');
    } catch (refreshError) {
      notifyError(refreshError instanceof Error ? refreshError.message : 'Unable to refresh MLS watches.');
    }
  }

  async function updateWatchStatus(viewId: string, status: 'active' | 'paused' | 'archived') {
    try {
      await sendJson(`/mls/watches/${viewId}/status?status=${status}`, {});
      await refreshSavedViews();
      notifySuccess(`MLS watch marked ${status}.`);
    } catch (statusError) {
      notifyError(statusError instanceof Error ? statusError.message : 'Unable to update watch status.');
    }
  }

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
      <section className={styles.hero}>
        <div>
          <div className={styles.eyebrow}>External inventory</div>
          <h1 className={styles.title}>MLS Listings</h1>
          <p className={styles.subtitle}>
            Browse external inventory from SimplyRETS without disturbing your internal listings workspace. Use this surface to research inventory and turn promising records into agent workflow.
          </p>
        </div>
        <div className={styles.heroActions}>
          <Link href="/workspace" className={styles.secondaryAction}>Back to Workspace</Link>
          <button type="button" className={styles.primaryAction} onClick={() => setFilters(initialFilters)}>Reset Filters</button>
        </div>
      </section>

      <section className={styles.panel}>
        <div className={styles.panelHeader}>
          <h2>MLS Search</h2>
          <span>{totalCount || listings.length} results</span>
        </div>
        <ListingFilters filters={filters} onChange={setFilters} />
        <div className={styles.savedSearchBar}>
          <input
            className={styles.searchInput}
            value={savedViewName}
            onChange={(event) => setSavedViewName(event.target.value)}
            placeholder="Save current MLS search"
          />
          <button type="button" className={styles.secondaryAction} onClick={saveCurrentView}>Save Search</button>
          <button type="button" className={styles.secondaryAction} onClick={refreshAllWatches}>Refresh Watches</button>
        </div>
        {savedViews.length ? (
          <div className={styles.savedSearchList}>
            {savedViews.map((view) => (
              <article key={view.id} className={styles.savedSearchCard}>
                <div>
                  <div className={styles.savedSearchName}>{view.name}</div>
                  <div className={styles.trackedMeta}>
                    {new Date(view.created_at).toLocaleString()} · {view.watch_status || 'active'}
                    {view.last_refreshed_at ? ` · refreshed ${new Date(view.last_refreshed_at).toLocaleString()}` : ''}
                  </div>
                </div>
                <div className={styles.bridgeActions}>
                  <button type="button" className={styles.secondaryAction} onClick={() => applySavedView(view)}>Apply</button>
                  <button type="button" className={styles.secondaryAction} onClick={() => refreshWatch(view.id)}>Refresh</button>
                  {view.watch_status !== 'paused' ? (
                    <button type="button" className={styles.secondaryAction} onClick={() => updateWatchStatus(view.id, 'paused')}>Pause</button>
                  ) : (
                    <button type="button" className={styles.secondaryAction} onClick={() => updateWatchStatus(view.id, 'active')}>Resume</button>
                  )}
                  <button type="button" className={styles.secondaryAction} onClick={() => updateWatchStatus(view.id, 'archived')}>Archive</button>
                  <button type="button" className={styles.secondaryAction} onClick={() => deleteSavedView(view.id)}>Delete</button>
                </div>
              </article>
            ))}
          </div>
        ) : null}
      </section>

      <section className={styles.panel}>
        <div className={styles.panelHeader}>
          <h2>Listings</h2>
          <span>{loading ? 'Loading…' : `Page ${currentPage} of ${totalPages}`}</span>
        </div>
        {error ? <div className={styles.message}>{error}</div> : null}
        <ListingGrid listings={listings} loading={loading || detailLoading} onOpen={openDetail} />
        <div className={styles.pagination}>
          <button
            type="button"
            className={styles.secondaryAction}
            onClick={() => setFilters((current) => ({ ...current, offset: Math.max(current.offset - PAGE_SIZE, 0) }))}
            disabled={filters.offset === 0}
          >
            Previous
          </button>
          <button
            type="button"
            className={styles.primaryAction}
            onClick={() => setFilters((current) => ({ ...current, offset: current.offset + PAGE_SIZE }))}
            disabled={filters.offset + PAGE_SIZE >= (totalCount || 0)}
          >
            Next
          </button>
        </div>
      </section>

      {selectedListing ? (
        <ListingDetail listing={selectedListing} onClose={() => setSelectedListing(null)} />
      ) : null}

      {selectedListing ? (
        <section className={styles.panel}>
          <div className={styles.panelHeader}>
            <h2>Workflow Bridge</h2>
            <span>{selectedListing.mlsId}</span>
          </div>
          <div className={styles.bridgeMeta}>
            <div className={styles.scoreBlock}>
              <span className={styles.scoreLabel}>Opportunity Fit</span>
              {selectedOpportunity ? (
                <div className={styles.scoreRow}>
                  <strong>{selectedOpportunity.score}/100</strong>
                  <ScoreBadge value={selectedOpportunity.score_label} variant={selectedOpportunity.priority} />
                </div>
              ) : (
                <strong>Track to score</strong>
              )}
            </div>
            <label className={styles.selectStack}>
              <span>Attach lead</span>
              <select value={selectedLeadId} onChange={(event) => setSelectedLeadId(event.target.value)} className={styles.select}>
                <option value="">Choose lead</option>
                {leads.map((lead) => (
                  <option key={lead.id} value={lead.id}>{lead.name} · {lead.heat_score}</option>
                ))}
              </select>
            </label>
          </div>
          {selectedOpportunity ? <p className={styles.bridgeSummary}>{selectedOpportunity.summary}</p> : null}
          <div className={styles.bridgeActions}>
            <button type="button" className={styles.primaryAction} onClick={trackSelectedListing}>Track Opportunity</button>
            <button
              type="button"
              className={styles.secondaryAction}
              onClick={attachLeadToSelectedOpportunity}
              disabled={!selectedOpportunity || !selectedLeadId}
            >
              Attach Lead
            </button>
            <button
              type="button"
              className={styles.secondaryAction}
              onClick={promoteSelectedOpportunity}
              disabled={!selectedOpportunity}
            >
              Promote to Pipeline
            </button>
            <button type="button" className={styles.primaryAction} onClick={() => createTaskFromMlsListing(selectedListing)}>Create Task</button>
            <Link href="/workspace" className={styles.secondaryAction}>Open Internal Workspace</Link>
          </div>
        </section>
      ) : null}

      <section className={styles.panel}>
        <div className={styles.panelHeader}>
          <h2>Tracked MLS Opportunities</h2>
          <span>{trackedOpportunities.length} tracked</span>
        </div>
        <div className={styles.trackedGrid}>
          {trackedOpportunities.length ? (
            trackedOpportunities.map((opportunity) => (
              <article key={opportunity.id} className={styles.trackedCard}>
                <div className={styles.trackedTop}>
                  <div>
                    <div className={styles.trackedAddress}>{opportunity.address}</div>
                    <div className={styles.trackedMeta}>
                      {opportunity.city || 'Market watch'} · {opportunity.status || 'Unknown status'} · {opportunity.mls_id}
                    </div>
                  </div>
                  <div className={styles.scoreRow}>
                    <strong>{opportunity.score}</strong>
                    <ScoreBadge value={opportunity.priority} variant={opportunity.priority} />
                  </div>
                </div>
                <p className={styles.bridgeSummary}>{opportunity.summary}</p>
                <div className={styles.trackedMeta}>
                  {opportunity.attached_lead_ids.length
                    ? `Attached leads: ${opportunity.attached_lead_ids.join(', ')}`
                    : 'No leads attached yet'}
                </div>
              </article>
            ))
          ) : (
            <div className={styles.emptyState}>Track strong MLS records here to keep external opportunities inside the agent workflow.</div>
          )}
        </div>
      </section>

      <section className={styles.panel}>
        <div className={styles.panelHeader}>
          <h2>Watch Change History</h2>
          <span>{watchHistory.length} recent events</span>
        </div>
        <div className={styles.savedSearchList}>
          {watchHistory.length ? (
            watchHistory.map((event) => (
              <article key={event.id} className={styles.savedSearchCard}>
                <div>
                  <div className={styles.savedSearchName}>{event.title}</div>
                  <div className={styles.trackedMeta}>{event.summary}</div>
                  <div className={styles.trackedMeta}>{new Date(event.created_at).toLocaleString()} · {event.watch_name}</div>
                </div>
                <div className={styles.scoreRow}>
                  <ScoreBadge value={event.priority} variant={event.priority} />
                </div>
              </article>
            ))
          ) : (
            <div className={styles.emptyState}>Refresh watches to capture MLS change history and buyer-match events.</div>
          )}
        </div>
      </section>
    </main>
  );
}
