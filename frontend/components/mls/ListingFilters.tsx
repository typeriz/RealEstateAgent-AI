'use client';

import type { MlsFiltersState } from '@/hooks/useMlsListings';

import styles from './mls.module.css';

export default function ListingFilters({
  filters,
  onChange,
}: {
  filters: MlsFiltersState;
  onChange: (next: MlsFiltersState) => void;
}) {
  function patch<K extends keyof MlsFiltersState>(key: K, value: MlsFiltersState[K]) {
    onChange({ ...filters, [key]: value, offset: key === 'offset' ? Number(value) : 0 });
  }

  return (
    <section className={styles.filters}>
      <input className={styles.input} value={filters.q} onChange={(event) => patch('q', event.target.value)} placeholder="Search address or keyword" />
      <input className={styles.input} value={filters.city} onChange={(event) => patch('city', event.target.value)} placeholder="City" />
      <input className={styles.input} type="number" value={filters.minprice} onChange={(event) => patch('minprice', event.target.value)} placeholder="Min price" />
      <input className={styles.input} type="number" value={filters.maxprice} onChange={(event) => patch('maxprice', event.target.value)} placeholder="Max price" />
      <select className={styles.select} value={filters.minbeds} onChange={(event) => patch('minbeds', event.target.value)}>
        <option value="">Beds</option>
        <option value="1">1+</option>
        <option value="2">2+</option>
        <option value="3">3+</option>
        <option value="4">4+</option>
        <option value="5">5+</option>
      </select>
      <select className={styles.select} value={filters.minbaths} onChange={(event) => patch('minbaths', event.target.value)}>
        <option value="">Baths</option>
        <option value="1">1+</option>
        <option value="2">2+</option>
        <option value="3">3+</option>
      </select>
      <select className={styles.select} value={filters.type} onChange={(event) => patch('type', event.target.value)}>
        <option value="">Property Type</option>
        <option value="Residential">Residential</option>
        <option value="Condo">Condo</option>
        <option value="Rental">Rental</option>
        <option value="Multi-Family">Multi-Family</option>
      </select>
      <select className={styles.select} value={filters.status} onChange={(event) => patch('status', event.target.value)}>
        <option value="">Status</option>
        <option value="Active">Active</option>
        <option value="Pending">Pending</option>
        <option value="Closed">Closed</option>
      </select>
    </section>
  );
}
