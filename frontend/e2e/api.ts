import type { Page, Request, Route } from 'playwright/test';

type ApiResponse =
  | {
      status?: number;
      body?: string;
      contentType?: string;
      headers?: Record<string, string>;
    }
  | {
      status?: number;
      json: unknown;
      headers?: Record<string, string>;
    };

type ApiHandler = (request: Request) => ApiResponse | Promise<ApiResponse>;

function isJsonResponse(response: ApiResponse): response is Extract<ApiResponse, { json: unknown }> {
  return 'json' in response;
}

async function fulfillApi(route: Route, response: ApiResponse) {
  const status = response.status ?? 200;
  const headers = response.headers ?? {};

  if (isJsonResponse(response)) {
    await route.fulfill({
      status,
      headers: {
        'content-type': 'application/json',
        ...headers,
      },
      body: JSON.stringify(response.json),
    });
    return;
  }

  await route.fulfill({
    status,
    headers: {
      'content-type': response.contentType ?? 'text/plain',
      ...headers,
    },
    body: response.body ?? '',
  });
}

export async function mockApi(page: Page, handlers: Record<string, ApiHandler>) {
  await page.route('**/api/**', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const key = `${request.method().toUpperCase()} ${url.pathname.replace(/^\/api/, '')}${url.search}`;
    const fallbackKey = `${request.method().toUpperCase()} ${url.pathname.replace(/^\/api/, '')}`;
    const handler = handlers[key] ?? handlers[fallbackKey];

    if (!handler) {
      await route.fulfill({
        status: 404,
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ detail: `No Playwright mock registered for ${key}` }),
      });
      return;
    }

    await fulfillApi(route, await handler(request));
  });
}

export function json(json: unknown, status = 200): ApiResponse {
  return { status, json };
}

export function text(body: string, contentType = 'text/plain', status = 200): ApiResponse {
  return { status, body, contentType };
}
