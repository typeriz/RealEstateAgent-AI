'use client';

import { useEffect, useState } from 'react';

import {
  geocodeAddress,
  getMapillaryUrl,
  getOpenStreetMapEmbedUrl,
  getOpenStreetMapSearchUrl,
  type GeocodeResult,
} from '@/lib/location';

type LocationPreviewProps = {
  address: string;
  title?: string;
  height?: number;
  compact?: boolean;
};

export default function LocationPreview({
  address,
  title = 'Location Context',
  height = 170,
  compact = false,
}: LocationPreviewProps) {
  const [location, setLocation] = useState<GeocodeResult | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!address.trim()) {
      setLocation(null);
      return;
    }

    let active = true;
    setLoading(true);

    geocodeAddress(address)
      .then((result) => {
        if (active) {
          setLocation(result);
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [address]);

  return (
    <div
      style={{
        display: 'grid',
        gap: compact ? 8 : 10,
        padding: compact ? 12 : 14,
        borderRadius: 18,
        background: 'rgba(8, 12, 20, 0.36)',
        border: '1px solid rgba(255, 255, 255, 0.08)',
        minWidth: 0,
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'center' }}>
        <strong style={{ fontSize: compact ? 13 : 14, color: '#fff' }}>{title}</strong>
        <a
          href={getOpenStreetMapSearchUrl(address)}
          target="_blank"
          rel="noreferrer"
          style={{ color: 'rgba(255, 255, 255, 0.7)', fontSize: 12, textDecoration: 'none', whiteSpace: 'nowrap' }}
        >
          Open Map
        </a>
      </div>

      {location ? (
        <iframe
          title={`${address} map preview`}
          src={getOpenStreetMapEmbedUrl(location.lat, location.lon)}
          loading="lazy"
          referrerPolicy="no-referrer-when-downgrade"
          style={{
            width: '100%',
            height,
            border: 0,
            borderRadius: 16,
            overflow: 'hidden',
            background: '#0f172a',
          }}
        />
      ) : (
        <div
          style={{
            minHeight: height,
            borderRadius: 16,
            display: 'grid',
            placeItems: 'center',
            padding: 16,
            textAlign: 'center',
            color: 'rgba(255, 255, 255, 0.72)',
            background:
              'radial-gradient(circle at 20% 20%, rgba(245, 158, 11, 0.18), transparent 30%), linear-gradient(135deg, rgba(15, 23, 42, 0.92), rgba(30, 41, 59, 0.82))',
          }}
        >
          {loading ? 'Locating address on OpenStreetMap...' : 'Map preview unavailable for this address.'}
        </div>
      )}

      <div style={{ display: 'grid', gap: compact ? 4 : 6, minWidth: 0 }}>
        <div style={{ fontSize: 12, color: 'rgba(255, 255, 255, 0.58)', lineHeight: 1.45, overflowWrap: 'anywhere' }}>
          {location?.label ?? address}
        </div>
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          <a
            href={getOpenStreetMapSearchUrl(address)}
            target="_blank"
              rel="noreferrer"
              style={{
                textDecoration: 'none',
                color: '#111827',
                background: '#f3ebdf',
                padding: '8px 12px',
                borderRadius: 999,
                fontWeight: 700,
                fontSize: 12,
              }}
            >
              Open Map
            </a>
          {!compact && location ? (
            <a
              href={getMapillaryUrl(location.lat, location.lon)}
              target="_blank"
              rel="noreferrer"
              style={{
                textDecoration: 'none',
                color: '#f4f1ec',
                background: 'rgba(255,255,255,0.08)',
                padding: '8px 12px',
                borderRadius: 999,
                fontWeight: 700,
                fontSize: 12,
                border: '1px solid rgba(255, 255, 255, 0.08)',
              }}
            >
              Try Street Imagery
            </a>
          ) : null}
        </div>
        {!compact ? (
          <div style={{ fontSize: 11, color: 'rgba(255, 255, 255, 0.58)', lineHeight: 1.4 }}>
            Street-level imagery depends on community coverage and may not exist for every listing.
          </div>
        ) : null}
      </div>
    </div>
  );
}
