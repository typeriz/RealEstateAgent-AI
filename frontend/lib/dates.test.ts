import { formatDateOnlyValue, formatDateValue, formatTimeValue } from './dates';

describe('date utilities', () => {
  const originalLanguage = window.navigator.language;

  afterEach(() => {
    Object.defineProperty(window.navigator, 'language', {
      configurable: true,
      value: originalLanguage,
    });
    jest.restoreAllMocks();
  });

  it('falls back to the runtime default locale when navigator.language is invalid', () => {
    Object.defineProperty(window.navigator, 'language', {
      configurable: true,
      value: 'undefined',
    });

    const dateSpy = jest.spyOn(Date.prototype, 'toLocaleString').mockReturnValue('Apr 14, 2026, 8:30 AM');
    const dateOnlySpy = jest.spyOn(Date.prototype, 'toLocaleDateString').mockReturnValue('Apr 14');
    const timeSpy = jest.spyOn(Date.prototype, 'toLocaleTimeString').mockReturnValue('8:30 AM');

    expect(formatDateValue('2026-04-14T15:30:00Z', { month: 'short' })).toBe('Apr 14, 2026, 8:30 AM');
    expect(formatDateOnlyValue('2026-04-14T15:30:00Z', { month: 'short', day: 'numeric' })).toBe('Apr 14');
    expect(formatTimeValue('2026-04-14T15:30:00Z', { hour: 'numeric', minute: '2-digit' })).toBe('8:30 AM');

    expect(dateSpy).toHaveBeenCalledWith(undefined, { month: 'short' });
    expect(dateOnlySpy).toHaveBeenCalledWith(undefined, { month: 'short', day: 'numeric' });
    expect(timeSpy).toHaveBeenCalledWith(undefined, { hour: 'numeric', minute: '2-digit' });
  });
});
