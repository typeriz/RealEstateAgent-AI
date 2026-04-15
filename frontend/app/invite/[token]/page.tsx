'use client';

import { useEffect, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';

import { useAuth } from '@/components/auth/AuthProvider';
import { fetchJson, sendJson } from '@/lib/api';
import { isSingleUserMode } from '@/lib/productMode';

import styles from '../../login/page.module.css';

export default function InvitePage() {
  const params = useParams<{ token: string }>();
  const router = useRouter();
  const { login } = useAuth();
  const singleUserMode = isSingleUserMode();
  const [invite, setInvite] = useState<any>(null);
  const [fullName, setFullName] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    if (singleUserMode) return;
    fetchJson(`/auth/invites/${params.token}`).then(setInvite).catch((err) => setError(err instanceof Error ? err.message : 'Invite unavailable.'));
  }, [params.token, singleUserMode]);

  async function accept() {
    try {
      const payload = await sendJson<{ access_token: string; user: any }>(`/auth/invites/${params.token}/accept`, { full_name: fullName, username, password });
      login(payload.access_token, payload.user);
      router.replace('/dashboard');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to accept invite.');
    }
  }

  return (
    <main className={styles.page}>
      <section className={styles.card}>
        {singleUserMode ? (
          <>
            <div className={styles.eyebrow}>Invites unavailable</div>
            <h1 className={styles.title}>Single-user mode</h1>
            <p className={styles.subtitle}>This build is running in single-user mode, so team invites and onboarding are disabled.</p>
            <button type="button" className={styles.button} onClick={() => router.replace('/login')}>Go to Sign In</button>
          </>
        ) : (
          <>
            <div className={styles.eyebrow}>Team Invite</div>
            <h1 className={styles.title}>{invite?.team_name || 'Join Team'}</h1>
            <p className={styles.subtitle}>{invite ? `${invite.email} · ${invite.role}` : 'Loading invite...'}</p>
            <label className={styles.field}><span>Full name</span><input className={styles.input} value={fullName} onChange={(event) => setFullName(event.target.value)} /></label>
            <label className={styles.field}><span>Username</span><input className={styles.input} value={username} onChange={(event) => setUsername(event.target.value)} /></label>
            <label className={styles.field}><span>Password</span><input className={styles.input} type="password" value={password} onChange={(event) => setPassword(event.target.value)} /></label>
            {error ? <div className={styles.error}>{error}</div> : null}
            <button type="button" className={styles.button} onClick={accept}>Accept Invite</button>
          </>
        )}
      </section>
    </main>
  );
}
