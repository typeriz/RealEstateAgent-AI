const { defineConfig, devices } = require('playwright/test');

const {
  resolveBaseUrl,
  resolveBrowserExecutablePath,
} = require('./scripts/playwright/harness.cjs');

const baseURL = resolveBaseUrl();
const browserPath = resolveBrowserExecutablePath();
const useLiveApp = process.env.PLAYWRIGHT_USE_LIVE_APP === '1';
const reuseExistingServer = process.env.PLAYWRIGHT_REUSE_EXISTING_SERVER === '1';

module.exports = defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  workers: 1,
  timeout: 30_000,
  expect: {
    timeout: 5_000,
  },
  reporter: [
    ['list'],
    ['html', { open: 'never' }],
  ],
  use: {
    ...devices['Desktop Chrome'],
    baseURL,
    browserName: 'chromium',
    headless: process.env.PLAYWRIGHT_HEADLESS !== '0',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
    actionTimeout: 10_000,
    navigationTimeout: 15_000,
    launchOptions: {
      executablePath: browserPath,
      args: ['--no-sandbox', '--disable-dev-shm-usage'],
    },
  },
  ...(useLiveApp
    ? {}
    : {
        webServer: {
          command: 'node ./scripts/playwright/serve-local.cjs',
          url: `${baseURL}/login`,
          cwd: __dirname,
          reuseExistingServer,
          timeout: 120_000,
        },
      }),
});
