import type {
  DashboardMetrics,
  LeadRecord,
  LeadStage,
  ListingDetail,
  PipelineItem,
  PipelineStage,
  RecentActivityItem,
  TaskPriority,
  TaskRecord,
} from '@/types/realtor';
import type { DashboardStats, ListingCard, LeadSummary } from '@/types/dashboard';

type LeadSeed = {
  id: number;
  name: string;
  email?: string | null;
  budget?: number | null;
  preferences?: string | null;
  stage: string;
  notes?: string | null;
  property_address?: string | null;
  source: string;
  last_contacted_at?: string | null;
  next_follow_up_at?: string | null;
  created_at: string;
};

export const stageLabels: Record<LeadStage | PipelineStage | string, string> = {
  new: 'New',
  contacted: 'Contacted',
  touring: 'Touring',
  offer: 'Offer',
  closed: 'Closed',
  lead: 'Lead',
  showing: 'Showing',
  pending: 'Pending',
};

export const priorityLabels: Record<TaskPriority | string, string> = {
  low: 'Low',
  medium: 'Medium',
  high: 'High',
};

export function formatCurrency(value: number) {
  return new Intl.NumberFormat(typeof navigator === 'undefined' ? undefined : navigator.language, {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 0,
  }).format(value);
}

export function formatShortDate(value?: string | null) {
  if (!value) return 'Today';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString(typeof navigator === 'undefined' ? undefined : navigator.language, { month: 'short', day: 'numeric' });
}

export function formatLongDate(value?: string | null) {
  if (!value) return 'Pending';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString(typeof navigator === 'undefined' ? undefined : navigator.language, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}

export function splitPreferences(preferences?: string[] | string | null) {
  if (!preferences) return [];
  if (Array.isArray(preferences)) return preferences.filter(Boolean);
  return preferences
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean);
}

export function normalizeListing(listing: ListingCard): ListingDetail {
  return {
    ...listing,
    lot_size_sqft: undefined,
    gallery_images: listing.image ? [listing.image] : [],
  };
}

export function normalizeLead(lead: LeadSummary | LeadSeed): LeadRecord {
  return {
    id: lead.id,
    name: lead.name,
    email: lead.email,
    stage: normalizeLeadStage(lead.stage),
    source: lead.source,
    property_address: lead.property_address,
    notes: `Interested in ${lead.property_address}.`,
    next_follow_up_at: null,
    last_contacted_at: lead.created_at,
    created_at: lead.created_at,
    preferences: [],
    budget: null,
    phone: null,
    interactions: [],
    status: lead.stage,
  } as LeadRecord & { status: string };
}

export function normalizeLeadStage(value?: string | null): LeadStage {
  const normalized = (value || 'new').toLowerCase();
  if (normalized === 'contacted' || normalized === 'touring' || normalized === 'offer' || normalized === 'closed') {
    return normalized;
  }
  return 'new';
}

export function normalizePipelineStage(value?: string | null): PipelineStage {
  const normalized = (value || 'lead').toLowerCase();
  if (normalized === 'showing' || normalized === 'offer' || normalized === 'pending' || normalized === 'closed') {
    return normalized;
  }
  return 'lead';
}

export function buildActivityFromStats(stats?: DashboardStats | null): RecentActivityItem[] {
  if (!stats) return [];

  return [
    ...stats.recent_entries.slice(0, 4).map((entry, index) => ({
      id: `${entry.kind}-${entry.created_at}-${index}`,
      type: entry.kind,
      title: `${entry.kind.charAt(0).toUpperCase()}${entry.kind.slice(1)} created`,
      description: summarizeActivity(entry.input),
      created_at: entry.created_at,
    })),
    ...stats.recent_leads.slice(0, 2).map((lead, index) => ({
      id: `lead-${lead.id}-${index}`,
      type: 'lead',
      title: lead.name,
      description: `${lead.property_address} | ${lead.source}`,
      created_at: lead.created_at,
    })),
  ];
}

function summarizeActivity(input: Record<string, unknown>) {
  const address = typeof input.address === 'string' ? input.address : null;
  const name = typeof input.lead_name === 'string' ? input.lead_name : null;
  const price = typeof input.property_price === 'number' ? formatCurrency(input.property_price) : null;
  return address || name || price || 'Recent activity';
}

export function buildDashboardFallback(stats: DashboardStats | null): DashboardMetrics {
  const featured_listings = stats?.featured_listings.map(normalizeListing) ?? [];
  const recent_leads = stats?.recent_leads.map(normalizeLead) ?? [];
  const activities = buildActivityFromStats(stats);
  const pipeline = buildPipelineFallback(featured_listings, recent_leads);
  const tasks = buildTasksFallback(recent_leads, featured_listings);

  return {
    active_listings: stats?.active_listings ?? featured_listings.length,
    new_leads: recent_leads.length,
    pending_deals: stats?.pending_listings ?? Math.max(pipeline.filter((item) => item.stage === 'pending').length, 1),
    pipeline_value: stats?.estimated_revenue ?? pipeline.reduce((total, item) => total + item.deal_value, 0),
    tasks_due_today: Math.max(tasks.filter((task) => task.status !== 'done').length, 1),
    recent_activity: activities,
    featured_listings,
    recent_leads,
    tasks,
    pipeline,
  };
}

export function buildPropertyFallback(
  listing: ListingCard | ListingDetail | null,
  stats: DashboardStats | null
): ListingDetail {
  const source = listing ?? stats?.featured_listings?.[0] ?? null;
  const normalized = source ? normalizeListing(source as ListingCard) : null;

  if (!normalized) {
    return {
      id: 0,
      image: '',
      gallery_images: [],
      price: 0,
      address: 'Listing unavailable',
      beds: 0,
      baths: 0,
      sqft: 0,
      status: 'available',
      city: 'Unknown',
      neighborhood: 'Unknown',
      views: 0,
      leads: 0,
      revenue: 0,
      description: 'Property detail could not be loaded from the backend yet.',
      property_type: 'Single-family home',
      notes: 'Backend detail endpoint pending.',
      features: [],
      upgrades: [],
      neighborhood_highlights: [],
      hoa_information: 'Pending',
      mls_description: null,
      social_version: null,
      luxury_version: null,
    };
  }

  return {
    ...normalized,
    notes: normalized.description ?? 'Review seller notes, photos, and marketing copy.',
    gallery_images: normalized.gallery_images?.length ? normalized.gallery_images : normalized.image ? [normalized.image] : [],
    features: ['Photo-ready presentation', 'Agent commentary', 'Portal export'],
    upgrades: ['Dark glass listing workspace', 'Map preview', 'AI-assisted copy'],
    neighborhood_highlights: ['Searchable by address', 'Linked to leads', 'Linked to tasks'],
    hoa_information: normalized.hoa_information ?? 'No HOA',
    mls_description: normalized.mls_description ?? normalized.description ?? null,
    social_version: normalized.social_version ?? null,
    luxury_version: normalized.luxury_version ?? null,
    lot_size_sqft: normalized.lot_size_sqft ?? null,
  };
}

export function buildPipelineFallback(listings: ListingDetail[], leads: LeadRecord[]): PipelineItem[] {
  const items: PipelineItem[] = [];
  const stageOrder: PipelineStage[] = ['lead', 'showing', 'offer', 'pending', 'closed'];

  listings.slice(0, 5).forEach((listing, index) => {
    const stage = stageOrder[index % stageOrder.length];
    items.push({
      id: listing.id,
      lead_id: leads[index]?.id ?? null,
      listing_id: listing.id,
      lead_name: leads[index]?.name ?? 'Buyer Lead',
      listing_address: listing.address,
      stage,
      deal_value: listing.price,
      probability: stage === 'closed' ? 100 : stage === 'pending' ? 85 : stage === 'offer' ? 65 : 42,
      days_in_stage: 2 + index * 3,
      next_action: stage === 'lead' ? 'Send intro package' : stage === 'showing' ? 'Confirm showing' : 'Review offer terms',
      updated_at: listing.updated_at ?? listing.created_at ?? null,
    });
  });

  return items;
}

export function buildTasksFallback(leads: LeadRecord[], listings: ListingDetail[]): TaskRecord[] {
  const tasks: TaskRecord[] = [];

  if (leads[0]) {
    tasks.push({
      id: 1,
      title: `Follow up with ${leads[0].name}`,
      due_date: new Date().toISOString(),
      priority: 'high',
      status: 'open',
      related_entity_type: 'lead',
      related_entity_id: leads[0].id,
      notes: leads[0].property_address ?? 'Lead follow-up',
    });
  }

  if (listings[0]) {
    tasks.push({
      id: 2,
      title: `Review listing copy for ${listings[0].address}`,
      due_date: new Date().toISOString(),
      priority: 'medium',
      status: 'open',
      related_entity_type: 'listing',
      related_entity_id: listings[0].id,
      notes: 'Check photo order, notes, and portal copy.',
    });
  }

  tasks.push({
    id: 3,
    title: 'Prepare pipeline update',
    due_date: new Date().toISOString(),
    priority: 'low',
    status: 'open',
    related_entity_type: 'pipeline',
    related_entity_id: listings[0]?.id ?? 0,
    notes: 'Move active transactions through showing and offer stages.',
  });

  return tasks;
}
