'use client';

import { useEffect, useState } from 'react';

import { fetchJson } from '@/lib/api';
import type { MlsListing, MlsListingsResponse } from '@/types/mls';

export interface MlsFiltersState {
  q: string;
  city: string;
  minprice: string;
  maxprice: string;
  minbeds: string;
  minbaths: string;
  type: string;
  status: string;
  limit: number;
  offset: number;
}

function buildQuery(filters: MlsFiltersState) {
  const params = new URLSearchParams();
  if (filters.q.trim()) params.set('q', filters.q.trim());
  if (filters.city.trim()) params.set('cities', filters.city.trim());
  if (filters.minprice.trim()) params.set('minprice', filters.minprice.trim());
  if (filters.maxprice.trim()) params.set('maxprice', filters.maxprice.trim());
  if (filters.minbeds.trim()) params.set('minbeds', filters.minbeds.trim());
  if (filters.minbaths.trim()) params.set('minbaths', filters.minbaths.trim());
  if (filters.type.trim()) params.set('type', filters.type.trim());
  if (filters.status.trim()) params.set('status', filters.status.trim());
  params.set('limit', String(filters.limit));
  params.set('offset', String(filters.offset));
  return params.toString();
}

export function useMlsListings(filters: MlsFiltersState) {
  const [listings, setListings] = useState<MlsListing[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [totalCount, setTotalCount] = useState<number>(0);

  useEffect(() => {
    const timeout = window.setTimeout(async () => {
      setLoading(true);
      setError(null);
      try {
        const query = buildQuery(filters);
        const response = await fetchJson<MlsListingsResponse>(`/mls/listings?${query}`);
        setListings(response.items ?? []);
        setTotalCount(response.total_count ?? response.items?.length ?? 0);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unable to load MLS listings.');
      } finally {
        setLoading(false);
      }
    }, 400);

    return () => window.clearTimeout(timeout);
  }, [filters]);

  return { listings, loading, error, totalCount };
}
