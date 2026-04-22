'use client';

import { useEffect, useState } from 'react';

import { parseDateValue } from './dates';

function isSupportedLocale(value: unknown): value is string {
  if (typeof value !== 'string') {
    return false;
  }

  const normalized = value.trim();
  if (!normalized) {
    return false;
  }

  const lowered = normalized.toLowerCase();
  if (lowered === 'undefined' || lowered === 'null') {
    return false;
  }

  try {
    return Intl.DateTimeFormat.supportedLocalesOf([normalized]).length > 0;
  } catch {
    return false;
  }
}

export function getClientLocale(fallback = 'en-US') {
  const normalizedFallback = isSupportedLocale(fallback) ? fallback.trim() : 'en-US';
  if (typeof navigator === 'undefined') {
    return normalizedFallback;
  }

  const candidate = typeof navigator.language === 'string' ? navigator.language.trim() : '';
  return isSupportedLocale(candidate) ? candidate : normalizedFallback;
}

export function useClientLocale(fallback = 'en-US') {
  const [locale, setLocale] = useState(fallback);

  useEffect(() => {
    const nextLocale = getClientLocale(fallback);
    setLocale((current) => current === nextLocale ? current : nextLocale);
  }, [fallback]);

  return locale;
}

export function formatCurrencyValue(
  value: unknown,
  locale: string | string[] = 'en-US',
  options?: Omit<Intl.NumberFormatOptions, 'style' | 'currency'>,
) {
  const amount = Number(value);
  return new Intl.NumberFormat(locale, {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 0,
    ...options,
  }).format(Number.isFinite(amount) ? amount : 0);
}

export function formatNumberValue(
  value: unknown,
  locale: string | string[] = 'en-US',
  options?: Intl.NumberFormatOptions,
) {
  const amount = Number(value);
  return new Intl.NumberFormat(locale, {
    maximumFractionDigits: 0,
    ...options,
  }).format(Number.isFinite(amount) ? amount : 0);
}

export function formatDateTimeValue(
  value: unknown,
  locale: string | string[] = 'en-US',
  options?: Intl.DateTimeFormatOptions,
) {
  const parsed = parseDateValue(value);
  if (!parsed) return null;
  return new Intl.DateTimeFormat(locale, options).format(parsed);
}

export function formatDateOnlyValue(
  value: unknown,
  locale: string | string[] = 'en-US',
  options?: Intl.DateTimeFormatOptions,
) {
  const parsed = parseDateValue(value);
  if (!parsed) return null;
  return new Intl.DateTimeFormat(locale, options).format(parsed);
}

export function formatTimeValue(
  value: unknown,
  locale: string | string[] = 'en-US',
  options?: Intl.DateTimeFormatOptions,
) {
  const parsed = parseDateValue(value);
  if (!parsed) return null;
  return new Intl.DateTimeFormat(locale, options).format(parsed);
}
