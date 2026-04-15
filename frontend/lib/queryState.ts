'use client';

type SearchParamSource = { toString(): string };

export function buildQueryRoute(
  pathname: string,
  searchParams: SearchParamSource,
  updates: Record<string, string | null | undefined>,
) {
  const nextParams = new URLSearchParams(searchParams.toString());

  Object.entries(updates).forEach(([key, value]) => {
    if (value == null || value === '') {
      nextParams.delete(key);
      return;
    }
    nextParams.set(key, value);
  });

  const nextQuery = nextParams.toString();
  return nextQuery ? `${pathname}?${nextQuery}` : pathname;
}

export function parsePositiveInteger(value: string | null) {
  if (!value) return null;
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}
