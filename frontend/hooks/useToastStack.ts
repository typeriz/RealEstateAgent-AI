'use client';

import { useEffect, useRef, useState } from 'react';

import type { ToastItem } from '@/components/ui/ToastStack';

type ToastTone = ToastItem['tone'];

export function useToastStack(timeoutMs = 4200) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const timeoutsRef = useRef<Record<string, number>>({});

  function dismissToast(id: string) {
    const timeoutId = timeoutsRef.current[id];
    if (timeoutId) {
      window.clearTimeout(timeoutId);
      delete timeoutsRef.current[id];
    }
    setToasts((current) => current.filter((toast) => toast.id !== id));
  }

  function showToast(title: string, tone: ToastTone = 'info') {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    setToasts((current) => [...current, { id, title, tone }]);
    timeoutsRef.current[id] = window.setTimeout(() => {
      dismissToast(id);
    }, timeoutMs);
  }

  function notifySuccess(title: string) {
    showToast(title, 'success');
  }

  function notifyError(title: string) {
    showToast(title, 'error');
  }

  useEffect(() => {
    const timeoutIds = timeoutsRef.current;
    return () => {
      Object.values(timeoutIds).forEach((timeoutId) => window.clearTimeout(timeoutId));
    };
  }, []);

  return {
    toasts,
    dismissToast,
    showToast,
    notifySuccess,
    notifyError,
  };
}
