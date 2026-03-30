'use client';

import { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { usePathname, useRouter } from 'next/navigation';

import { fetchJson } from '@/lib/api';
import type { TeamAgent } from '@/types/dashboard';

type AuthUser = {
  id: number;
  username: string;
  full_name?: string | null;
  email: string;
  team_id?: number | null;
  team_name?: string | null;
  role: 'admin' | 'broker' | 'team_lead' | 'agent';
  is_active: boolean;
};

type AuthContextValue = {
  user: AuthUser | null;
  loading: boolean;
  isAuthenticated: boolean;
  login: (token: string, user: AuthUser) => void;
  logout: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);
const TOKEN_KEY = 'reauth-token';
const PUBLIC_PATHS = new Set(['/login']);
const SESSION_BOOTSTRAP_TIMEOUT_MS = 8000;

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = window.localStorage.getItem(TOKEN_KEY);
    if (!token) {
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), SESSION_BOOTSTRAP_TIMEOUT_MS);
    let active = true;
    fetchJson<{ authenticated: boolean; user: AuthUser | null }>('/auth/me', { signal: controller.signal })
      .then((payload) => {
        if (!active) return;
        if (payload.authenticated && payload.user) {
          setUser(payload.user);
          return;
        }
        window.localStorage.removeItem(TOKEN_KEY);
        setUser(null);
      })
      .catch(() => {
        if (!active) return;
        window.localStorage.removeItem(TOKEN_KEY);
        setUser(null);
      })
      .finally(() => {
        window.clearTimeout(timeoutId);
        if (!active) return;
        setLoading(false);
      });

    return () => {
      active = false;
      window.clearTimeout(timeoutId);
      controller.abort();
    };
  }, []);

  useEffect(() => {
    if (loading) return;
    if (!user && !PUBLIC_PATHS.has(pathname)) {
      router.replace('/login');
    }
    if (user && pathname === '/login') {
      router.replace('/dashboard');
    }
  }, [loading, pathname, router, user]);

  const value = useMemo<AuthContextValue>(() => ({
    user,
    loading,
    isAuthenticated: !!user,
    login: (token, nextUser) => {
      window.localStorage.setItem(TOKEN_KEY, token);
      setUser(nextUser);
    },
    logout: async () => {
      try {
        await fetchJson('/auth/logout', { method: 'POST' });
      } catch {}
      window.localStorage.removeItem(TOKEN_KEY);
      setUser(null);
      router.replace('/login');
    },
  }), [loading, router, user]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside AuthProvider');
  return context;
}
