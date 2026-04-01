const EMAIL_ADDRESS_PATTERN = /^[A-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Z0-9-]+(?:\.[A-Z0-9-]+)+$/i;

export function normalizeEmailAddress(value: string | null | undefined): string {
  return (value || '').trim();
}

export function isValidEmailAddress(value: string | null | undefined): boolean {
  const normalized = normalizeEmailAddress(value);
  return Boolean(normalized) && EMAIL_ADDRESS_PATTERN.test(normalized);
}

export function getEmailValidationMessage(value: string | null | undefined): string | null {
  const normalized = normalizeEmailAddress(value);
  if (!normalized) {
    return null;
  }
  return isValidEmailAddress(normalized) ? null : 'Enter a valid email address before sending.';
}
