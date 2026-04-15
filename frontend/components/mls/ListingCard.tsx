'use client';

import { formatCurrencyValue, formatNumberValue, getClientLocale } from '@/lib/locale';
import type { MlsListing } from '@/types/mls';

import styles from './mls.module.css';

function badgeClass(status: string | null | undefined) {
  const normalized = (status || '').toLowerCase();
  if (normalized.includes('active')) return styles.badgeActive;
  if (normalized.includes('pending')) return styles.badgePending;
  if (normalized.includes('closed')) return styles.badgeClosed;
  return styles.badgeNeutral;
}

export default function ListingCard({
  listing,
  onOpen,
}: {
  listing: MlsListing;
  onOpen: (mlsId: string) => void;
}) {
  const locale = getClientLocale();

  return (
    <button type="button" className={styles.card} onClick={() => onOpen(listing.mlsId)}>
      <div
        className={styles.cardImage}
        style={listing.photos?.[0] ? { backgroundImage: `linear-gradient(180deg, rgba(255,255,255,0.08), transparent 30%), url(${listing.photos[0]})` } : undefined}
      />
      <div className={styles.cardBody}>
        <div className={styles.cardTop}>
          <strong className={styles.cardPrice}>{listing.listPrice ? formatCurrencyValue(listing.listPrice, locale) : 'Price unavailable'}</strong>
          <span className={`${styles.badge} ${badgeClass(listing.status)}`}>{listing.status || 'Unknown'}</span>
        </div>
        <div className={styles.cardAddress}>{listing.address?.full || 'Address unavailable'}</div>
        <div className={styles.cardMeta}>
          <span>{listing.bedrooms ?? '-'} bd</span>
          <span>{listing.bathrooms ?? '-'} ba</span>
          <span>{listing.property?.area ? `${formatNumberValue(listing.property.area, locale)} sqft` : 'sqft n/a'}</span>
        </div>
      </div>
    </button>
  );
}
