'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';

import { useAuth } from '@/components/auth/AuthProvider';
import { sendJson } from '@/lib/api';

import styles from './page.module.css';

export default function LoginPage() {
  const router = useRouter();
  const { login } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [working, setWorking] = useState(false);
  const [error, setError] = useState('');

  async function submit() {
    setWorking(true);
    setError('');
    try {
      const payload = await sendJson<{ access_token: string; token_type: string; user: any }>('/auth/login', { email, password });
      login(payload.access_token, payload.user);
      router.replace('/dashboard');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to sign in.');
    } finally {
      setWorking(false);
    }
  }

  return (
    <main className={styles.page}>
      <section className={styles.card}>
        <div className={styles.eyebrow}>Secure Access</div>
        <h1 className={styles.title}>Sign in to your team workspace</h1>
        <p className={styles.subtitle}>Broker and agent access is now authenticated and tenant-scoped.</p>
        <label className={styles.field}>
          <span>Email</span>
          <input
            className={styles.input}
            type="email"
            name="email"
            autoComplete="email"
            inputMode="email"
            spellCheck={false}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </label>
        <label className={styles.field}>
          <span>Password</span>
          <input
            className={styles.input}
            type="password"
            name="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        {error ? <div className={styles.error} aria-live="polite">{error}</div> : null}
        <button type="button" className={styles.button} onClick={submit} disabled={working}>
          {working ? 'Signing in…' : 'Sign In'}
        </button>
      </section>
    </main>
  );
}
