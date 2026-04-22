import {
  formatCurrencyValue,
  formatDateOnlyValue,
  formatDateTimeValue,
  formatNumberValue,
  formatTimeValue,
  getClientLocale,
} from './locale';

describe('locale utilities', () => {
  const originalLanguage = window.navigator.language;

  afterEach(() => {
    Object.defineProperty(window.navigator, 'language', {
      configurable: true,
      value: originalLanguage,
    });
    jest.restoreAllMocks();
  });

  it('prefers the browser locale when one is available', () => {
    Object.defineProperty(window.navigator, 'language', {
      configurable: true,
      value: 'fr-CA',
    });

    expect(getClientLocale()).toBe('fr-CA');
    expect(getClientLocale('en-US')).toBe('fr-CA');
  });

  it('falls back when the browser locale is not a valid language tag', () => {
    Object.defineProperty(window.navigator, 'language', {
      configurable: true,
      value: 'undefined',
    });

    expect(getClientLocale()).toBe('en-US');
    expect(getClientLocale('en-GB')).toBe('en-GB');
  });

  it('passes the selected locale into currency formatting', () => {
    const format = jest.fn(() => '$1,250');
    const numberFormatSpy = jest.spyOn(Intl, 'NumberFormat').mockImplementation(
      ((locale?: string | string[], options?: Intl.NumberFormatOptions) => ({
        format: (value: number) => format(value),
      })) as unknown as typeof Intl.NumberFormat,
    );

    expect(formatCurrencyValue(1250, 'fr-CA')).toBe('$1,250');
    expect(numberFormatSpy).toHaveBeenCalledWith('fr-CA', expect.objectContaining({
      style: 'currency',
      currency: 'USD',
      maximumFractionDigits: 0,
    }));
    expect(format).toHaveBeenCalledWith(1250);
  });

  it('passes the selected locale into date-time formatting', () => {
    const dateTimeFormatSpy = jest.spyOn(Intl, 'DateTimeFormat').mockImplementation(
      ((locale?: string | string[], options?: Intl.DateTimeFormatOptions) => ({
        format: () => '14 avr., 08 h 30',
      })) as unknown as typeof Intl.DateTimeFormat,
    );

    expect(formatDateTimeValue('2026-04-14T15:30:00Z', 'fr-CA', {
      month: 'short',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
    })).toBe('14 avr., 08 h 30');
    expect(dateTimeFormatSpy).toHaveBeenCalledWith('fr-CA', {
      month: 'short',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
    });
  });

  it('passes the selected locale into date-only, time-only, and numeric formatting', () => {
    const dateTimeFormatSpy = jest.spyOn(Intl, 'DateTimeFormat').mockImplementation(
      ((locale?: string | string[], options?: Intl.DateTimeFormatOptions) => ({
        format: () => options?.hour ? '08 h 30' : '14 avr.',
      })) as unknown as typeof Intl.DateTimeFormat,
    );
    const numberFormatSpy = jest.spyOn(Intl, 'NumberFormat').mockImplementation(
      ((locale?: string | string[], options?: Intl.NumberFormatOptions) => ({
        format: () => '1 250',
      })) as unknown as typeof Intl.NumberFormat,
    );

    expect(formatDateOnlyValue('2026-04-14T15:30:00Z', 'fr-CA', { month: 'short', day: 'numeric' })).toBe('14 avr.');
    expect(formatTimeValue('2026-04-14T15:30:00Z', 'fr-CA', { hour: 'numeric', minute: '2-digit' })).toBe('08 h 30');
    expect(formatNumberValue(1250, 'fr-CA')).toBe('1 250');

    expect(dateTimeFormatSpy).toHaveBeenNthCalledWith(1, 'fr-CA', {
      month: 'short',
      day: 'numeric',
    });
    expect(dateTimeFormatSpy).toHaveBeenNthCalledWith(2, 'fr-CA', {
      hour: 'numeric',
      minute: '2-digit',
    });
    expect(numberFormatSpy).toHaveBeenCalledWith('fr-CA', expect.objectContaining({
      maximumFractionDigits: 0,
    }));
  });
});
