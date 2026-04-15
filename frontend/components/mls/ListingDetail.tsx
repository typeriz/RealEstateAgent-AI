'use client';

import { useState } from 'react';

import { formatCurrencyValue, formatDateOnlyValue, formatNumberValue, getClientLocale } from '@/lib/locale';
import type { MlsListing } from '@/types/mls';

import styles from './mls.module.css';

export default function ListingDetail({
  listing,
  onClose,
}: {
  listing: MlsListing;
  onClose: () => void;
}) {
  const [photoIndex, setPhotoIndex] = useState(0);
  const locale = getClientLocale();
  const photos = listing.photos?.length ? listing.photos : [];
  const activePhoto = photos[photoIndex];

  return (
    <div className={styles.detailOverlay}>
      <div className={styles.detailPanel}>
        <div className={styles.detailHeader}>
          <div>
            <div className={styles.detailTitle}>{listing.address?.full || 'MLS Listing'}</div>
            <div className={styles.detailSubtitle}>
              {listing.listPrice ? formatCurrencyValue(listing.listPrice, locale) : 'Price unavailable'} | {listing.status || 'Unknown status'}
            </div>
          </div>
          <button type="button" className={styles.closeButton} onClick={onClose}>Close</button>
        </div>

        <div className={styles.detailImage} style={activePhoto ? { backgroundImage: `linear-gradient(180deg, rgba(255,255,255,0.08), transparent 30%), url(${activePhoto})` } : undefined} />

        {photos.length > 1 ? (
          <div className={styles.photoRail}>
            {photos.map((photo, index) => (
              <button
                key={`${photo}-${index}`}
                type="button"
                className={index === photoIndex ? styles.photoThumbActive : styles.photoThumb}
                aria-label={`View photo ${index + 1} of ${photos.length}`}
                aria-pressed={index === photoIndex}
                onClick={() => setPhotoIndex(index)}
              />
            ))}
          </div>
        ) : null}

        <div className={styles.detailMetaGrid}>
          <div className={styles.detailMetaCard}><span>Beds</span><strong>{listing.bedrooms ?? '-'}</strong></div>
          <div className={styles.detailMetaCard}><span>Baths</span><strong>{listing.bathrooms ?? '-'}</strong></div>
          <div className={styles.detailMetaCard}><span>Sqft</span><strong>{listing.property?.area ? formatNumberValue(listing.property.area, locale) : 'n/a'}</strong></div>
          <div className={styles.detailMetaCard}><span>List Date</span><strong>{listing.listDate ? formatDateOnlyValue(listing.listDate, locale) : 'n/a'}</strong></div>
        </div>

        <div className={styles.detailSection}>
          <h3>Description</h3>
          <p>{listing.remarks || 'No remarks provided for this MLS record.'}</p>
        </div>

        <div className={styles.detailSection}>
          <h3>Listing Agent</h3>
          <p>
            {[listing.agent?.firstName, listing.agent?.lastName].filter(Boolean).join(' ') || 'Agent unavailable'}
            {' | '}
            {listing.office?.name || 'Office unavailable'}
          </p>
        </div>
      </div>
    </div>
  );
}
