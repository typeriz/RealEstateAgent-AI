'use client';

import type { MlsListing } from '@/types/mls';

import ListingCard from './ListingCard';
import styles from './mls.module.css';

export default function ListingGrid({
  listings,
  loading,
  onOpen,
}: {
  listings: MlsListing[];
  loading: boolean;
  onOpen: (mlsId: string) => void;
}) {
  if (loading) {
    return (
      <section className={styles.grid}>
        {Array.from({ length: 6 }).map((_, index) => (
          <div key={index} className={styles.skeleton} />
        ))}
      </section>
    );
  }

  if (listings.length === 0) {
    return <section className={styles.emptyState}>No listings found for the current MLS filter set.</section>;
  }

  return (
    <section className={styles.grid}>
      {listings.map((listing) => (
        <ListingCard key={listing.mlsId} listing={listing} onOpen={onOpen} />
      ))}
    </section>
  );
}
