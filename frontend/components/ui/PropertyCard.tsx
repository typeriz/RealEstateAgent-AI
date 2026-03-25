'use client';

import { useRouter } from 'next/navigation';
import type { KeyboardEvent, ReactNode } from 'react';

import { getOpenStreetMapSearchUrl } from '@/lib/location';
import type { ListingCard } from '@/types/dashboard';

import InsightCard from './InsightCard';
import Tag from './Tag';
import styles from './PropertyCard.module.css';

type PropertyCardProps = ListingCard & {
  href?: string;
  onClick?: () => void;
  footer?: ReactNode;
};

const statusVariant: Record<ListingCard['status'], 'primary' | 'active' | 'secondary'> = {
  available: 'primary',
  pending: 'active',
  sold: 'secondary',
};

export default function PropertyCard({
  id,
  image,
  price,
  address,
  beds,
  baths,
  sqft,
  status,
  city,
  neighborhood,
  views,
  leads,
  revenue,
  description,
  tags,
  insights,
  href,
  onClick,
  footer,
}: PropertyCardProps) {
  const router = useRouter();
  const destination = href ?? `/properties/${id}`;

  function openDetails() {
    if (onClick) {
      onClick();
      return;
    }
    router.push(destination);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      openDetails();
    }
  }

  return (
    <article className={`${styles.card} ${styles.clickable}`} onClick={openDetails} onKeyDown={handleKeyDown} role="link" tabIndex={0}>
      <div className={styles.media}>
        {image ? <img src={image} alt={address} className={styles.mediaImage} /> : null}
        <div className={styles.badge}>
          <Tag variant={statusVariant[status]} size="sm">
            {status}
          </Tag>
        </div>
      </div>
      <div className={styles.body}>
        <div className={styles.headline}>
          <div className={styles.price}>${price.toLocaleString()}</div>
          <div className={styles.address}>{address}</div>
          <div className={styles.meta}>
            {neighborhood}, {city}
          </div>
        </div>
        <div className={styles.facts}>
          <span>{beds} bd</span>
          <span>{baths} ba</span>
          <span>{sqft.toLocaleString()} sqft</span>
        </div>
        {description ? <p className={styles.description}>{description}</p> : null}
        {tags.length > 0 ? (
          <div className={styles.tags}>
            {tags.map((tag) => (
              <Tag key={tag} variant="secondary" size="sm">
                {tag}
              </Tag>
            ))}
          </div>
        ) : null}
        {insights.length > 0 ? (
          <div className={styles.insights}>
            {insights.slice(0, 2).map((insight) => (
              <InsightCard key={insight.id} insight={insight} />
            ))}
          </div>
        ) : null}
        <div className={styles.stats}>
          <div>
            <div className={styles.statLabel}>Views</div>
            <div className={styles.statValue}>{views}</div>
          </div>
          <div>
            <div className={styles.statLabel}>Leads</div>
            <div className={styles.statValue}>{leads}</div>
          </div>
          <div>
            <div className={styles.statLabel}>Revenue</div>
            <div className={styles.statValue}>${revenue.toLocaleString()}</div>
          </div>
        </div>
        <div className={styles.actions}>
          <a
            href={getOpenStreetMapSearchUrl(address)}
            target="_blank"
            rel="noreferrer"
            className={styles.mapLink}
            onClick={(event) => event.stopPropagation()}
          >
            Open Map
          </a>
          <button
            type="button"
            className={styles.detailLink}
            onClick={(event) => {
              event.stopPropagation();
              openDetails();
            }}
          >
            View Details
          </button>
          {footer}
        </div>
      </div>
    </article>
  );
}
