'use client';

import { useEffect, useState, type FormEvent } from 'react';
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
  const [ready, setReady] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    setReady(true);
  }, []);

  async function submit(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    if (!ready || working) {
      return;
    }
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
        <form className={styles.form} onSubmit={(event) => void submit(event)}>
          <div className={styles.eyebrow}>Secure Access</div>
          <h1 className={styles.title}>Sign in to your workspace</h1>
          <p className={styles.subtitle}>Secure access to your personal real estate operator workspace.</p>
          <label className={styles.field}>
            <span>Email</span>
            <input
              className={styles.input}
              type="email"
              name="email"
              autoComplete="email"
              inputMode="email"
              spellCheck={false}
              disabled={!ready || working}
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
              disabled={!ready || working}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          {error ? <div className={styles.error} aria-live="polite">{error}</div> : null}
          <button type="submit" className={styles.button} disabled={!ready || working}>
            {!ready ? 'Preparing secure sign-in…' : working ? 'Signing in…' : 'Sign In'}
          </button>
        </form>
      </section>
    </main>
  );
}
