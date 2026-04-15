let mockAgentMode = true;
let mockSingleUserMode = true;

jest.mock('@/lib/productMode', () => ({
  isAgentMode: () => mockAgentMode,
  isSingleUserMode: () => mockSingleUserMode,
}));

describe('systemRoutes', () => {
  beforeEach(() => {
    jest.resetModules();
    mockAgentMode = true;
    mockSingleUserMode = true;
  });

  it('omits automation from command surfaces in single-user mode even outside agent mode', () => {
    mockAgentMode = false;
    mockSingleUserMode = true;

    jest.isolateModules(() => {
      const { systemRoutes } = require('./systemRoutes');
      expect(systemRoutes.some((item: { route: string }) => item.route === '/automation')).toBe(false);
    });
  });

  it('omits automation from command surfaces in agent mode', () => {
    mockAgentMode = true;
    mockSingleUserMode = false;

    jest.isolateModules(() => {
      const { systemRoutes } = require('./systemRoutes');
      expect(systemRoutes.some((item: { route: string }) => item.route === '/automation')).toBe(false);
    });
  });

  it('keeps automation available in broker mode', () => {
    mockAgentMode = false;
    mockSingleUserMode = false;

    jest.isolateModules(() => {
      const { systemRoutes } = require('./systemRoutes');
      expect(systemRoutes.some((item: { route: string }) => item.route === '/automation')).toBe(true);
    });
  });
});
