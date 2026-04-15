import { PRODUCT_MODE, isAgentMode, isBrokerMode, isSingleUserMode } from './productMode';

describe('product mode helpers', () => {
  it('defaults the app into single-user mode', () => {
    expect(isSingleUserMode()).toBe(true);
  });

  it('keeps the current agent-mode shell behavior unchanged', () => {
    expect(PRODUCT_MODE).toBe('agent');
    expect(isAgentMode()).toBe(true);
    expect(isBrokerMode()).toBe(false);
  });
});
