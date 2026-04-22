'use client';

function normalizeLocaleInput(locale?: string | string[]): string | string[] | undefined {
  const rawValues = Array.isArray(locale)
    ? locale
    : [locale ?? (typeof navigator === 'undefined' ? undefined : navigator.language)];

  const candidates = rawValues.flatMap((value) => {
    if (typeof value !== 'string') {
      return [];
    }

    const normalized = value.trim();
    if (!normalized) {
      return [];
    }

    const lowered = normalized.toLowerCase();
    if (lowered === 'undefined' || lowered === 'null') {
      return [];
    }

    return [normalized];
  });

  if (!candidates.length) {
    return undefined;
  }

  try {
    const supported = Intl.DateTimeFormat.supportedLocalesOf(candidates);
    if (!supported.length) {
      return undefined;
    }
    return Array.isArray(locale) ? supported : supported[0];
  } catch {
    return undefined;
  }
}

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
  locale?: string | string[],
): string | null {
  const parsed = parseDateValue(value);
  if (!parsed) return null;
  return parsed.toLocaleString(normalizeLocaleInput(locale), options);
}

export function formatDateOnlyValue(
  value: unknown,
  options?: Intl.DateTimeFormatOptions,
  locale?: string | string[],
): string | null {
  const parsed = parseDateValue(value);
  if (!parsed) return null;
  return parsed.toLocaleDateString(normalizeLocaleInput(locale), options);
}

export function formatTimeValue(
  value: unknown,
  options?: Intl.DateTimeFormatOptions,
  locale?: string | string[],
): string | null {
  const parsed = parseDateValue(value);
  if (!parsed) return null;
  return parsed.toLocaleTimeString(normalizeLocaleInput(locale), options);
}

export function dateSortValue(value: unknown): number {
  const parsed = parseDateValue(value);
  return parsed ? parsed.getTime() : 0;
}
