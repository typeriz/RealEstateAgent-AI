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

type SmokeAuthUser = {
  id: number;
  username: string;
  full_name?: string | null;
  email: string;
  team_id?: number | null;
  team_name?: string | null;
  role: 'admin' | 'broker' | 'team_lead' | 'agent';
  is_active: boolean;
};

type SmokeAuthOptions = {
  token?: string;
  user?: SmokeAuthUser;
};

const DEFAULT_SMOKE_AUTH_USER: SmokeAuthUser = {
  id: 7,
  username: 'riz',
  full_name: 'Riz Aziz',
  email: 'riz@northstarrealty.ai',
  team_id: 1,
  team_name: 'Northstar Realty',
  role: 'admin',
  is_active: true,
};

const DEFAULT_SMOKE_AUTH_TOKEN = 'playwright-smoke-token';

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

function buildAuthenticatedHandlers(user: SmokeAuthUser): Record<string, ApiHandler> {
  return {
    'GET /auth/me': () => json({ authenticated: true, user }),
    'POST /auth/logout': () => json({ ok: true }),
    'GET /assistant/providers/status': () =>
      json({
        selected_provider: 'ollama',
        selected_model: 'gemma4-26b-unsloth:latest',
        fallback_provider: 'ollama',
        providers: [
          {
            id: 'ollama',
            label: 'Ollama',
            configured: true,
            healthy: true,
            selected: true,
            model: 'gemma4-26b-unsloth:latest',
            capabilities: {
              supports_streaming: true,
              supports_json_mode: true,
              supports_native_tool_calling: false,
            },
          },
        ],
      }),
    'GET /assistant/preferences': () =>
      json({
        preferred_provider: 'ollama',
        preferred_model: 'gemma4-26b-unsloth:latest',
        assistant_name: 'Ziza',
        tone_style: 'warm',
        confirm_high_risk_actions: true,
        assistant_auto_mode: 'assist',
        learning_enabled: true,
      }),
    'GET /assistant/learning/insights': () =>
      json({
        learning_enabled: true,
        summary: 'Learning in progress.',
        highlights: [],
        message_insights: [],
        priority_insights: [],
        auto_mode_insights: [],
        sample_count: 0,
        updated_at: null,
      }),
    'GET /assistant/daily-brief': () =>
      json({
        summary: 'Smoke brief ready.',
        hot_leads_count: 0,
        overdue_tasks_count: 0,
        upcoming_events_count: 0,
        deals_at_risk_count: 0,
        unread_messages_count: 0,
        pending_documents_count: 0,
        priority_items: [],
        generated_at: '2026-04-03T18:10:00Z',
      }),
    'POST /assistant/sessions': () =>
      json({
        id: 'smoke-session',
        title: 'Smoke session',
        route: '/command-center',
        entity_context: {},
        summary: null,
        created_at: '2026-04-03T18:00:00Z',
        updated_at: '2026-04-03T18:00:00Z',
        attachments: [],
        messages: [],
      }),
    'GET /assistant/sessions/smoke-session': () =>
      json({
        id: 'smoke-session',
        title: 'Smoke session',
        route: '/command-center',
        entity_context: {},
        summary: null,
        created_at: '2026-04-03T18:00:00Z',
        updated_at: '2026-04-03T18:00:00Z',
        attachments: [],
        messages: [],
      }),
  };
}

export async function mockAuthenticatedApi(
  page: Page,
  handlers: Record<string, ApiHandler>,
  options?: SmokeAuthOptions,
) {
  const user = options?.user ?? DEFAULT_SMOKE_AUTH_USER;
  const token = options?.token ?? DEFAULT_SMOKE_AUTH_TOKEN;

  await page.addInitScript(
    ({ storedToken, storedUser }) => {
      if (typeof window === 'undefined' || !/^https?:$/.test(window.location.protocol)) {
        return;
      }

      try {
        const storage = window.localStorage;
        if (!storage || typeof storage.setItem !== 'function') {
          return;
        }
        storage.setItem('reauth-token', storedToken);
        storage.setItem('reauth-user', JSON.stringify(storedUser));
      } catch {
        // Sandboxed iframe and preview contexts can deny storage access during bootstrap.
      }
    },
    { storedToken: token, storedUser: user },
  );

  await mockApi(page, {
    ...buildAuthenticatedHandlers(user),
    ...handlers,
  });
}

export function json(json: unknown, status = 200): ApiResponse {
  return { status, json };
}

export function text(body: string, contentType = 'text/plain', status = 200): ApiResponse {
  return { status, body, contentType };
}

