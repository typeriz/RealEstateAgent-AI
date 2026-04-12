let mockAgentMode = true;

jest.mock('@/lib/productMode', () => ({
  isAgentMode: () => mockAgentMode,
}));

describe('systemRoutes', () => {
  beforeEach(() => {
    jest.resetModules();
  });

  it('omits automation from command surfaces in agent mode', () => {
    mockAgentMode = true;

    jest.isolateModules(() => {
      const { systemRoutes } = require('./systemRoutes');
      expect(systemRoutes.some((item: { route: string }) => item.route === '/automation')).toBe(false);
    });
  });

  it('keeps automation available in broker mode', () => {
    mockAgentMode = false;

    jest.isolateModules(() => {
      const { systemRoutes } = require('./systemRoutes');
      expect(systemRoutes.some((item: { route: string }) => item.route === '/automation')).toBe(true);
    });
  });
});
