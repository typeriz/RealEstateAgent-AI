export type LeadStage = 'new' | 'contacted' | 'touring' | 'offer' | 'closed';
export type PipelineStage = 'lead' | 'showing' | 'offer' | 'pending' | 'closed';
export type TaskPriority = 'low' | 'medium' | 'high';
export type TaskStatus = 'open' | 'done';

export interface ListingDetail {
  id: number;
  image: string;
  gallery_images?: string[];
  price: number;
  address: string;
  beds: number;
  baths: number;
  sqft: number;
  status: 'available' | 'pending' | 'sold';
  city: string;
  neighborhood: string;
  views: number;
  leads: number;
  revenue: number;
  description?: string | null;
  property_type: string;
  created_at?: string | null;
  updated_at?: string | null;
  notes?: string | null;
  lot_size_sqft?: number | null;
  features?: string[];
  upgrades?: string[];
  neighborhood_highlights?: string[];
  hoa_information?: string | null;
  mls_description?: string | null;
  social_version?: string | null;
  luxury_version?: string | null;
}

export interface LeadInteraction {
  id?: number | string;
  type: 'call' | 'text' | 'email' | 'showing' | 'note';
  note: string;
  created_at: string;
}

export interface LeadRecord {
  id: number;
  name: string;
  phone?: string | null;
  email?: string | null;
  budget?: number | null;
  preferences?: string[] | string | null;
  stage: LeadStage | string;
  status?: string;
  notes?: string | null;
  property_address?: string | null;
  source?: string | null;
  last_contacted_at?: string | null;
  next_follow_up_at?: string | null;
  interactions?: LeadInteraction[];
  created_at?: string | null;
  updated_at?: string | null;
}

export interface TaskRecord {
  id: number;
  title: string;
  due_date: string;
  priority: TaskPriority | string;
  status: TaskStatus | string;
  related_entity_type: 'listing' | 'lead' | 'pipeline' | string;
  related_entity_id: number;
  notes?: string | null;
}

export interface PipelineItem {
  id: number;
  lead_id?: number | null;
  listing_id?: number | null;
  lead_name: string;
  listing_address: string;
  stage: PipelineStage | string;
  deal_value: number;
  probability?: number | null;
  days_in_stage?: number | null;
  next_action?: string | null;
  updated_at?: string | null;
}

export interface RecentActivityItem {
  id: string;
  type: string;
  title: string;
  description: string;
  created_at: string;
  related_entity_type?: string | null;
  related_entity_id?: number | null;
}

export interface DashboardMetrics {
  active_listings: number;
  new_leads: number;
  pending_deals: number;
  pipeline_value: number;
  tasks_due_today: number;
  recent_activity: RecentActivityItem[];
  featured_listings: ListingDetail[];
  recent_leads: LeadRecord[];
  tasks: TaskRecord[];
  pipeline: PipelineItem[];
}
