import { test as base } from 'playwright/test';

const { resolveBaseUrl } = require('../scripts/playwright/harness.cjs') as typeof import('../scripts/playwright/harness');

const AUTH_BYPASS_COOKIE = {
  name: 'playwright-smoke-auth',
  value: '1',
  domain: new URL(resolveBaseUrl()).hostname,
  path: '/',
  httpOnly: false,
  secure: false,
  sameSite: 'Lax' as const,
};

const appOrigin = new URL(resolveBaseUrl()).origin;

function isFirstPartyUrl(rawUrl: string) {
  try {
    return new URL(rawUrl).origin === appOrigin;
  } catch {
    return false;
  }
}

function isBenignNextRscAbort(request: {
  failure(): { errorText?: string } | null;
  method(): string;
  resourceType(): string;
  url(): string;
}) {
  if (request.method() !== 'GET' || request.resourceType() !== 'fetch') {
    return false;
  }
  if (request.failure()?.errorText !== 'net::ERR_ABORTED') {
    return false;
  }

  try {
    return new URL(request.url()).searchParams.has('_rsc');
  } catch {
    return false;
  }
}

export const test = base.extend({
  page: async ({ page, context }, use) => {
    const failures: string[] = [];

    await context.addCookies([AUTH_BYPASS_COOKIE]);
    await page.addInitScript(() => {
      if (typeof window === 'undefined' || !/^https?:$/.test(window.location.protocol)) {
        return;
      }

      const persistSmokeAuth = (kind: 'localStorage' | 'sessionStorage') => {
        try {
          const storage = window[kind];
          if (!storage || typeof storage.setItem !== 'function') {
            return;
          }
          storage.setItem('playwright-smoke-auth', '1');
        } catch {
          // Some browser contexts can deny storage access during early bootstrap.
        }
      };

      persistSmokeAuth('localStorage');
      persistSmokeAuth('sessionStorage');
    });

    const onPageError = (error: Error) => {
      failures.push(`Unhandled page error: ${error.stack || error.message}`);
    };

    const onConsole = (message: { type(): string; text(): string; location(): { url?: string } }) => {
      if (message.type() !== 'error') {
        return;
      }
      const location = message.location().url;
      if (location && !isFirstPartyUrl(location)) {
        return;
      }
      failures.push(`Console error: ${message.text()}`);
    };

    const onRequestFailed = (request: {
      failure(): { errorText?: string } | null;
      method(): string;
      resourceType(): string;
      url(): string;
    }) => {
      if (request.resourceType() === 'websocket') {
        return;
      }
      if (!isFirstPartyUrl(request.url())) {
        return;
      }
      if (isBenignNextRscAbort(request)) {
        return;
      }
      failures.push(
        `Request failed: ${request.method()} ${request.url()} (${request.resourceType()}) ${request.failure()?.errorText || 'unknown error'}`,
      );
    };

    page.on('pageerror', onPageError);
    page.on('console', onConsole);
    page.on('requestfailed', onRequestFailed);

    await use(page);

    page.off('pageerror', onPageError);
    page.off('console', onConsole);
    page.off('requestfailed', onRequestFailed);

    if (failures.length) {
      throw new Error(`Browser failures were captured during the test:\n${failures.join('\n')}`);
    }
  },
});

export { expect } from 'playwright/test';
