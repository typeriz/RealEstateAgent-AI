export interface MlsAddress {
  full?: string | null;
  city?: string | null;
  state?: string | null;
}

export interface MlsAgent {
  firstName?: string | null;
  lastName?: string | null;
}

export interface MlsOffice {
  name?: string | null;
}

export interface MlsProperty {
  area?: number | null;
}

export interface MlsListing {
  mlsId: string;
  listPrice?: number | null;
  bedrooms?: number | null;
  bathrooms?: number | null;
  photos?: string[];
  status?: string | null;
  remarks?: string | null;
  listDate?: string | null;
  property?: MlsProperty | null;
  address?: MlsAddress | null;
  agent?: MlsAgent | null;
  office?: MlsOffice | null;
}

export interface MlsListingsResponse {
  items: MlsListing[];
  total_count?: number | null;
  limit?: number | null;
  offset?: number | null;
}

export interface MlsTrackedOpportunity {
  id: number;
  mls_id: string;
  address: string;
  city?: string | null;
  state?: string | null;
  status?: string | null;
  property_type?: string | null;
  list_price?: number | null;
  bedrooms?: number | null;
  bathrooms?: number | null;
  sqft?: number | null;
  photo?: string | null;
  source_url?: string | null;
  score: number;
  score_label: 'high-fit' | 'watch' | 'low-fit';
  priority: 'low' | 'medium' | 'high';
  summary: string;
  attached_lead_ids: number[];
  created_at?: string | null;
  updated_at?: string | null;
}
