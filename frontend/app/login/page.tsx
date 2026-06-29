'use client';

import { useEffect, useState, type FormEvent } from 'react';
import { useRouter } from 'next/navigation';

import { useAuth } from '@/components/auth/AuthProvider';
import { fetchJson, sendJson } from '@/lib/api';

import styles from './page.module.css';

type AuthPayload = {
  access_token: string;
  token_type: string;
  user: any;
};

export default function LoginPage() {
  const router = useRouter();
  const { login } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [workspaceName, setWorkspaceName] = useState('');
  const [needsSetup, setNeedsSetup] = useState(false);
  const [working, setWorking] = useState(false);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    fetchJson<{ needs_setup: boolean }>('/auth/setup/status')
      .then((payload) => {
        if (active) setNeedsSetup(Boolean(payload.needs_setup));
      })
      .catch(() => {
        if (active) setNeedsSetup(false);
      })
      .finally(() => {
        if (active) setReady(true);
      });
    return () => {
      active = false;
    };
  }, []);

  function usernameFromEmail(value: string) {
    const localPart = value.split('@')[0] || 'owner';
    const normalized = localPart.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '');
    return normalized || 'owner';
  }

  async function submit(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    if (!ready || working) {
      return;
    }
    setWorking(true);
    setError('');
    try {
      const payload = needsSetup
        ? await sendJson<AuthPayload>('/auth/setup/owner', {
            username: usernameFromEmail(email),
            full_name: fullName,
            email,
            password,
            team_name: workspaceName,
          })
        : await sendJson<AuthPayload>('/auth/login', { email, password });
      login(payload.access_token, payload.user);
      router.replace('/dashboard');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to sign in.');
    } finally {
      setWorking(false);
    }
  }

  const title = needsSetup ? 'Create your owner account' : 'Sign in to your workspace';
  const subtitle = needsSetup
    ? 'Set up the first local owner account for this self-hosted workspace.'
    : 'Secure access to your personal real estate operator workspace.';

  return (
    <main className={styles.page}>
      <section className={styles.card}>
        <form className={styles.form} onSubmit={(event) => void submit(event)}>
          <div className={styles.eyebrow}>Secure Access</div>
          <h1 className={styles.title}>{title}</h1>
          <p className={styles.subtitle}>{subtitle}</p>
          {needsSetup ? (
            <>
              <label className={styles.field}>
                <span>Full name</span>
                <input
                  className={styles.input}
                  type="text"
                  name="full_name"
                  autoComplete="name"
                  disabled={!ready || working}
                  value={fullName}
                  onChange={(event) => setFullName(event.target.value)}
                />
              </label>
              <label className={styles.field}>
                <span>Workspace name</span>
                <input
                  className={styles.input}
                  type="text"
                  name="workspace_name"
                  autoComplete="organization"
                  disabled={!ready || working}
                  value={workspaceName}
                  onChange={(event) => setWorkspaceName(event.target.value)}
                />
              </label>
            </>
          ) : null}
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
              autoComplete={needsSetup ? 'new-password' : 'current-password'}
              disabled={!ready || working}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          {error ? <div className={styles.error} aria-live="polite">{error}</div> : null}
          <button type="submit" className={styles.button} disabled={!ready || working}>
            {!ready
              ? 'Preparing secure sign-in...'
              : working
                ? needsSetup ? 'Creating account...' : 'Signing in...'
                : needsSetup ? 'Create Owner Account' : 'Sign In'}
          </button>
        </form>
      </section>
    </main>
  );
}
