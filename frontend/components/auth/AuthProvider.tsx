'use client';

import { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { usePathname, useRouter } from 'next/navigation';

import { ApiError, fetchJson } from '@/lib/api';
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
const USER_KEY = 'reauth-user';
const SESSION_BOOTSTRAP_TIMEOUT_MS = 8000;

function isPublicPath(pathname: string | null): boolean {
  if (!pathname) return false;
  return pathname === '/login' || pathname.startsWith('/invite/');
}

function readCachedUser(): AuthUser | null {
  if (typeof window === 'undefined') return null;
  const raw = window.localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthUser;
  } catch {
    window.localStorage.removeItem(USER_KEY);
    return null;
  }
}

function cacheUser(nextUser: AuthUser | null) {
  if (typeof window === 'undefined') return;
  if (!nextUser) {
    window.localStorage.removeItem(USER_KEY);
    return;
  }
  window.localStorage.setItem(USER_KEY, JSON.stringify(nextUser));
}

function clearSessionCache() {
  if (typeof window === 'undefined') return;
  window.localStorage.removeItem(TOKEN_KEY);
  window.localStorage.removeItem(USER_KEY);
}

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
    const cachedUser = readCachedUser();
    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), SESSION_BOOTSTRAP_TIMEOUT_MS);
    let active = true;
    fetchJson<{ authenticated: boolean; user: AuthUser | null }>('/auth/me', { signal: controller.signal })
      .then((payload) => {
        if (!active) return;
        if (payload.authenticated && payload.user) {
          setUser(payload.user);
          cacheUser(payload.user);
          return;
        }
        clearSessionCache();
        setUser(null);
      })
      .catch((error: unknown) => {
        if (!active) return;
        if (error instanceof ApiError && error.status === 401) {
          clearSessionCache();
          setUser(null);
          return;
        }
        if (cachedUser) {
          setUser(cachedUser);
          return;
        }
        clearSessionCache();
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
    if (!user && !isPublicPath(pathname)) {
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
      cacheUser(nextUser);
      setUser(nextUser);
    },
    logout: async () => {
      try {
        await fetchJson('/auth/logout', { method: 'POST' });
      } catch {}
      clearSessionCache();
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
