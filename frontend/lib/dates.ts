'use client';

export function parseDateValue(value: unknown): Date | null {
  if (value instanceof Date) {
    return Number.isNaN(value.getTime()) ? null : value;
  }
  if (typeof value !== 'string' || !value.trim()) {
    return null;
  }
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

export function formatDateValue(
  value: unknown,
  options?: Intl.DateTimeFormatOptions,
  locale: string | string[] | undefined = typeof navigator === 'undefined' ? undefined : navigator.language,
): string | null {
  const parsed = parseDateValue(value);
  if (!parsed) return null;
  return parsed.toLocaleString(locale, options);
}

export function formatDateOnlyValue(
  value: unknown,
  options?: Intl.DateTimeFormatOptions,
  locale: string | string[] | undefined = typeof navigator === 'undefined' ? undefined : navigator.language,
): string | null {
  const parsed = parseDateValue(value);
  if (!parsed) return null;
  return parsed.toLocaleDateString(locale, options);
}

export function formatTimeValue(
  value: unknown,
  options?: Intl.DateTimeFormatOptions,
  locale: string | string[] | undefined = typeof navigator === 'undefined' ? undefined : navigator.language,
): string | null {
  const parsed = parseDateValue(value);
  if (!parsed) return null;
  return parsed.toLocaleTimeString(locale, options);
}

export function dateSortValue(value: unknown): number {
  const parsed = parseDateValue(value);
  return parsed ? parsed.getTime() : 0;
}
