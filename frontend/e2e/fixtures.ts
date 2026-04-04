import { test as base } from 'playwright/test';

import { resolveBaseUrl } from '../scripts/playwright/harness.cjs';

const appOrigin = new URL(resolveBaseUrl()).origin;

function isFirstPartyUrl(rawUrl: string) {
  try {
    return new URL(rawUrl).origin === appOrigin;
  } catch {
    return false;
  }
}

export const test = base.extend({
  page: async ({ page }, use) => {
    const failures: string[] = [];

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
