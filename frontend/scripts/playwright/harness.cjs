const fs = require('fs');

const DEFAULT_BROWSER_CANDIDATES = [
  '/usr/bin/brave-browser',
  '/usr/bin/chromium-browser',
];

function parsePort(value, fallback) {
  if (value === undefined || value === '') {
    return fallback;
  }
  const port = Number.parseInt(String(value), 10);
  if (!Number.isInteger(port) || port < 1 || port > 65_535) {
    throw new Error(`Invalid Playwright port "${value}". Set PLAYWRIGHT_PORT to an integer between 1 and 65535.`);
  }
  return port;
}

function resolveListenHost() {
  return process.env.PLAYWRIGHT_HOST || '127.0.0.1';
}

function resolveClientHost() {
  const host = resolveListenHost();
  if (host === '0.0.0.0' || host === '::') {
    return '127.0.0.1';
  }
  return host;
}

function resolvePort() {
  return parsePort(process.env.PLAYWRIGHT_PORT, 3001);
}

function resolveBaseUrl() {
  const configured = process.env.PLAYWRIGHT_BASE_URL;
  if (!configured) {
    return `http://${resolveClientHost()}:${resolvePort()}`;
  }

  let url;
  try {
    url = new URL(configured);
  } catch {
    throw new Error(
      `Invalid PLAYWRIGHT_BASE_URL "${configured}". Use an absolute URL such as http://127.0.0.1:3001.`,
    );
  }

  if (!/^https?:$/.test(url.protocol)) {
    throw new Error(`Unsupported PLAYWRIGHT_BASE_URL protocol "${url.protocol}". Only http and https are supported.`);
  }

  if (url.pathname !== '/' || url.search || url.hash) {
    throw new Error(`PLAYWRIGHT_BASE_URL must point at the site origin only. Received "${configured}".`);
  }

  return url.origin;
}

function resolveApiBaseUrl() {
  const configured = process.env.PLAYWRIGHT_API_URL;
  if (!configured) {
    return 'http://127.0.0.1:8000/api';
  }

  let url;
  try {
    url = new URL(configured);
  } catch {
    throw new Error(
      `Invalid PLAYWRIGHT_API_URL "${configured}". Use an absolute URL such as http://127.0.0.1:8000/api.`,
    );
  }

  if (!/^https?:$/.test(url.protocol)) {
    throw new Error(`Unsupported PLAYWRIGHT_API_URL protocol "${url.protocol}". Only http and https are supported.`);
  }

  return url.pathname.endsWith('/api') ? url.origin + url.pathname.replace(/\/+$/, '') : `${url.origin}${url.pathname.replace(/\/+$/, '')}/api`;
}

function resolveBrowserExecutablePath() {
  const configured = process.env.PLAYWRIGHT_BROWSER_PATH;
  const candidates = configured ? [configured, ...DEFAULT_BROWSER_CANDIDATES] : DEFAULT_BROWSER_CANDIDATES;
  const seen = new Set();

  for (const candidate of candidates) {
    if (!candidate || seen.has(candidate)) continue;
    seen.add(candidate);
    try {
      fs.accessSync(candidate, fs.constants.X_OK);
      return candidate;
    } catch {}
  }

  throw new Error(
    `No supported Playwright browser executable was found. Checked: ${Array.from(seen).join(', ')}. ` +
      'Install Brave at /usr/bin/brave-browser, use /usr/bin/chromium-browser, or set PLAYWRIGHT_BROWSER_PATH explicitly.',
  );
}

module.exports = {
  resolveApiBaseUrl,
  resolveBaseUrl,
  resolveBrowserExecutablePath,
  resolveClientHost,
  resolveListenHost,
  resolvePort,
};
