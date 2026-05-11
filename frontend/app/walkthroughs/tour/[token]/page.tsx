'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { useParams } from 'next/navigation';

import GaussianSplatViewer from '@/components/walkthrough/GaussianSplatViewer';
import { fetchJson } from '@/lib/api';
import type { WalkthroughViewerResponse } from '@/types/walkthroughs';

import styles from './page.module.css';

export default function SharedWalkthroughTourPage() {
  const params = useParams<{ token: string }>();
  const [viewer, setViewer] = useState<WalkthroughViewerResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!params?.token) return;
    setLoading(true);
    fetchJson<WalkthroughViewerResponse>(`/walkthroughs/shared/${params.token}/viewer`)
      .then(setViewer)
      .catch((viewerError: Error) => setError(viewerError.message))
      .finally(() => setLoading(false));
  }, [params?.token]);

  if (loading) {
    return <main className={styles.page}>Loading walkthrough...</main>;
  }

  if (error || !viewer) {
    return (
      <main className={styles.page}>
        <section className={styles.state}>
          <h1>Walkthrough unavailable</h1>
          <p>{error || 'This tour link is expired or unavailable.'}</p>
          <Link href="/" className={styles.link}>Return to RealEstateAgent AI</Link>
        </section>
      </main>
    );
  }

  return (
    <main className={styles.page}>
      <section className={styles.hero}>
        <span>Shared listing tour</span>
        <h1>{viewer.walkthrough.title}</h1>
        <p>{viewer.walkthrough.property_address || '3D walkthrough preview'}</p>
      </section>
      <GaussianSplatViewer viewer={viewer} />
    </main>
  );
}
