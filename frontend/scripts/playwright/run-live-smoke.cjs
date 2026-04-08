const fs = require('fs');
const path = require('path');
const { spawn, spawnSync } = require('child_process');

const {
  resolveApiBaseUrl,
  resolveBaseUrl,
  resolveBrowserExecutablePath,
  resolveListenHost,
  resolvePort,
} = require('./harness.cjs');

const frontendDir = path.resolve(__dirname, '..', '..');
const cleanScript = path.join(frontendDir, 'scripts', 'clean-next-dev.mjs');
const nextBin = path.join(frontendDir, 'node_modules', 'next', 'dist', 'bin', 'next');
const smokeSpecs = [
  'e2e/login.smoke.spec.ts',
  'e2e/command-center.smoke.spec.ts',
  'e2e/downloads.smoke.spec.ts',
  'e2e/automation.smoke.spec.ts',
];
const startupTimeoutMs = Number.parseInt(process.env.PLAYWRIGHT_STARTUP_TIMEOUT_MS || '120000', 10);
const probeTimeoutMs = Number.parseInt(process.env.PLAYWRIGHT_PROBE_TIMEOUT_MS || '5000', 10);
const probeIntervalMs = Number.parseInt(process.env.PLAYWRIGHT_PROBE_INTERVAL_MS || '1000', 10);
const stableProbeCount = Number.parseInt(process.env.PLAYWRIGHT_STABLE_PROBE_COUNT || '2', 10);
const smokeRoutes = ['/login', '/command-center', '/downloads', '/automation'];
const requireBackendPreflight = process.env.PLAYWRIGHT_REQUIRE_BACKEND === '1';

class EnvironmentError extends Error {
  constructor(message) {
    super(message);
    this.name = 'EnvironmentError';
  }
}

function log(message) {
  process.stdout.write(`[live-smoke] ${message}\n`);
}

function isHeadedMode() {
  const value = String(process.env.PLAYWRIGHT_HEADLESS ?? '').trim().toLowerCase();
  return value === '0' || value === 'false' || value === 'no';
}

function hasDisplayServer() {
  return Boolean(process.env.DISPLAY || process.env.WAYLAND_DISPLAY);
}

function hasCommand(command) {
  const result = spawnSync('bash', ['-lc', `command -v ${command}`], {
    cwd: frontendDir,
    env: process.env,
    stdio: 'ignore',
  });
  return result.status === 0;
}

function logError(message) {
  process.stderr.write(`[live-smoke] ${message}\n`);
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function normalizeUrl(url) {
  return url.replace(/\/+$/, '');
}

function isLocalHostname(hostname) {
  const value = hostname.toLowerCase();
  return value === 'localhost' || value === '127.0.0.1' || value === '::1';
}

function shouldManageLocalServer(baseUrl) {
  const url = new URL(baseUrl);
  return isLocalHostname(url.hostname);
}

function readProcText(filePath) {
  try {
    return fs.readFileSync(filePath, 'utf8');
  } catch {
    return null;
  }
}

function listFrontendNextDevProcesses() {
  const procEntries = fs.readdirSync('/proc', { withFileTypes: true });
  const matches = [];

  for (const entry of procEntries) {
    if (!entry.isDirectory() || !/^\d+$/.test(entry.name)) {
      continue;
    }

    const pid = Number.parseInt(entry.name, 10);
    if (!Number.isInteger(pid) || pid <= 1 || pid === process.pid || pid === process.ppid) {
      continue;
    }

    const cmdline = readProcText(`/proc/${pid}/cmdline`);
    if (!cmdline) {
      continue;
    }

    const parts = cmdline.split('\0').filter(Boolean);
    const command = parts.join(' ');
    if (!command.includes('node_modules/next/dist/bin/next') || !parts.includes('dev')) {
      continue;
    }

    let cwd;
    try {
      cwd = fs.realpathSync(`/proc/${pid}/cwd`);
    } catch {
      continue;
    }

    if (cwd !== frontendDir) {
      continue;
    }

    matches.push({ pid, command });
  }

  return matches;
}

function isPidAlive(pid) {
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

async function terminateProcess(pid, signal, waitMs) {
  try {
    process.kill(pid, signal);
  } catch {
    return;
  }

  const deadline = Date.now() + waitMs;
  while (Date.now() < deadline) {
    if (!isPidAlive(pid)) {
      return;
    }
    await sleep(200);
  }
}

async function killStaleNextDevProcesses() {
  const stale = listFrontendNextDevProcesses();
  if (!stale.length) {
    log('No stale frontend Next.js dev processes found.');
    return;
  }

  log(`Stopping ${stale.length} stale frontend Next.js dev process${stale.length === 1 ? '' : 'es'}.`);
  for (const proc of stale) {
    log(`Terminating pid ${proc.pid}: ${proc.command}`);
    await terminateProcess(proc.pid, 'SIGTERM', 5_000);
  }

  const survivors = stale.filter((proc) => isPidAlive(proc.pid));
  for (const proc of survivors) {
    log(`Force killing pid ${proc.pid}.`);
    await terminateProcess(proc.pid, 'SIGKILL', 2_000);
  }

  const remaining = stale.filter((proc) => isPidAlive(proc.pid));
  if (remaining.length) {
    throw new EnvironmentError(
      `Unable to stop stale frontend Next.js dev process(es): ${remaining.map((proc) => proc.pid).join(', ')}.`,
    );
  }
}

async function runNodeScript(scriptPath, extraEnv = {}) {
  await new Promise((resolve, reject) => {
    const child = spawn(process.execPath, [scriptPath], {
      cwd: frontendDir,
      env: { ...process.env, ...extraEnv },
      stdio: 'inherit',
    });

    child.on('error', reject);
    child.on('exit', (code, signal) => {
      if (signal) {
        reject(new EnvironmentError(`Process ${path.basename(scriptPath)} exited via signal ${signal}.`));
        return;
      }
      if (code !== 0) {
        reject(new EnvironmentError(`Process ${path.basename(scriptPath)} exited with code ${code}.`));
        return;
      }
      resolve();
    });
  });
}

async function fetchWithTimeout(url, timeoutMs) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    return await fetch(url, {
      signal: controller.signal,
      headers: {
        'cache-control': 'no-cache',
      },
    });
  } catch (error) {
    if (error && typeof error === 'object' && error.name === 'AbortError') {
      throw new EnvironmentError(`Timed out after ${timeoutMs}ms while requesting ${url}.`);
    }
    const message = error instanceof Error ? error.message : String(error);
    throw new EnvironmentError(`Request to ${url} failed: ${message}`);
  } finally {
    clearTimeout(timer);
  }
}

function collectNextAssetUrls(html, baseUrl) {
  const matches = html.matchAll(/(?:src|href)=["']([^"'?#]+(?:\?[^"']*)?)["']/g);
  const assetUrls = new Set();

  for (const match of matches) {
    const rawValue = match[1];
    try {
      const assetUrl = new URL(rawValue, baseUrl);
      if (assetUrl.origin !== new URL(baseUrl).origin) {
        continue;
      }
      if (!assetUrl.pathname.startsWith('/_next/')) {
        continue;
      }
      assetUrls.add(assetUrl.href);
    } catch {}
  }

  return Array.from(assetUrls);
}

async function assertRouteAssetsHealthy(baseUrl, routePath) {
  const routeUrl = new URL(routePath, baseUrl).href;
  const response = await fetchWithTimeout(routeUrl, probeTimeoutMs);
  const body = await response.text();

  if (!response.ok) {
    throw new EnvironmentError(`Frontend route ${routeUrl} returned ${response.status} ${response.statusText}.`);
  }

  const contentType = response.headers.get('content-type') || '';
  if (!/text\/html|application\/xhtml\+xml/i.test(contentType)) {
    throw new EnvironmentError(`Frontend route ${routeUrl} returned unexpected content type "${contentType}".`);
  }

  const assetUrls = collectNextAssetUrls(body, baseUrl);
  if (!assetUrls.length) {
    throw new EnvironmentError(`Frontend route ${routeUrl} did not reference any Next.js assets.`);
  }

  for (const assetUrl of assetUrls) {
    const assetResponse = await fetchWithTimeout(assetUrl, probeTimeoutMs);
    if (!assetResponse.ok) {
      throw new EnvironmentError(
        `Frontend asset ${assetUrl} returned ${assetResponse.status} ${assetResponse.statusText} while validating ${routeUrl}.`,
      );
    }
  }
}

async function waitForStableFrontend(baseUrl, options = {}) {
  let attempts = 0;
  let stablePasses = 0;
  let lastError = 'frontend preflight did not start';
  const deadline = Date.now() + startupTimeoutMs;

  while (Date.now() < deadline) {
    if (typeof options.check === 'function') {
      options.check();
    }

    attempts += 1;
    try {
      for (const routePath of smokeRoutes) {
        await assertRouteAssetsHealthy(baseUrl, routePath);
      }
      stablePasses += 1;
      log(`Frontend stability probe ${stablePasses}/${stableProbeCount} passed at ${baseUrl}.`);
      if (stablePasses >= stableProbeCount) {
        return;
      }
      await sleep(probeIntervalMs);
      continue;
    } catch (error) {
      stablePasses = 0;
      lastError = error instanceof Error ? error.message : String(error);
      await sleep(probeIntervalMs);
    }
  }

  throw new EnvironmentError(`Frontend at ${baseUrl} did not become stable after ${attempts} probe attempts. ${lastError}`);
}

function resolveBackendProbeUrls(apiBaseUrl) {
  const configured = process.env.PLAYWRIGHT_API_HEALTH_URL;
  if (configured) {
    return [configured];
  }

  const normalizedApiBase = normalizeUrl(apiBaseUrl);
  const apiOrigin = normalizedApiBase.replace(/\/api$/, '');
  return Array.from(
    new Set([
      `${normalizedApiBase}/health`,
      `${apiOrigin}/api/health`,
      `${apiOrigin}/health`,
    ]),
  );
}

async function verifyBackendReachability(apiBaseUrl) {
  const probeUrls = resolveBackendProbeUrls(apiBaseUrl);
  const failures = [];

  for (const probeUrl of probeUrls) {
    try {
      const response = await fetchWithTimeout(probeUrl, probeTimeoutMs);
      if (response.status >= 500) {
        failures.push(`${probeUrl} -> ${response.status} ${response.statusText}`);
        continue;
      }
      log(`Backend reachability probe passed via ${probeUrl} (${response.status} ${response.statusText}).`);
      return;
    } catch (error) {
      failures.push(error instanceof Error ? error.message : String(error));
    }
  }

  throw new EnvironmentError(
    `Backend API preflight failed for ${apiBaseUrl}. Checked: ${probeUrls.join(', ')}. Details: ${failures.join(' | ')}`,
  );
}

function prefixOutput(stream, prefix) {
  return (chunk) => {
    const text = String(chunk);
    const lines = text.split(/\r?\n/);
    for (let index = 0; index < lines.length; index += 1) {
      const line = lines[index];
      if (!line) {
        continue;
      }
      stream.write(`${prefix}${line}\n`);
    }
  };
}

function startLocalNextServer(baseUrl, apiBaseUrl) {
  const host = resolveListenHost();
  const port = String(resolvePort());
  const env = {
    NEXT_TELEMETRY_DISABLED: '1',
    CI: process.env.CI || '1',
    NEXT_PUBLIC_APP_URL: baseUrl,
    NEXT_PUBLIC_API_URL: apiBaseUrl,
  };

  log(`Starting clean local Next.js dev server at ${baseUrl}.`);
  const child = spawn(process.execPath, [nextBin, 'dev', '-H', host, '-p', port], {
    cwd: frontendDir,
    env: { ...process.env, ...env },
    stdio: ['ignore', 'pipe', 'pipe'],
  });

  child.stdout.on('data', prefixOutput(process.stdout, '[next] '));
  child.stderr.on('data', prefixOutput(process.stderr, '[next] '));

  return child;
}

async function runPlaywright(baseUrl, apiBaseUrl, extraArgs) {
  const browserPath = resolveBrowserExecutablePath();
  const playwrightArgs = [
    path.join(frontendDir, 'node_modules', 'playwright', 'cli.js'),
    'test',
    '--config=playwright.config.js',
    ...smokeSpecs,
    ...extraArgs,
  ];
  const env = {
    ...process.env,
    PLAYWRIGHT_USE_LIVE_APP: '1',
    PLAYWRIGHT_BASE_URL: baseUrl,
    PLAYWRIGHT_API_URL: apiBaseUrl,
    PLAYWRIGHT_BROWSER_PATH: browserPath,
  };

  let command = process.execPath;
  let args = playwrightArgs;

  if (isHeadedMode() && !hasDisplayServer()) {
    if (!hasCommand('xvfb-run')) {
      throw new EnvironmentError(
        'Headed Playwright requires a display server or xvfb-run. Install xvfb or provide a valid DISPLAY.',
      );
    }
    command = 'xvfb-run';
    args = ['-a', process.execPath, ...playwrightArgs];
    log('No display server detected. Launching headed Playwright under xvfb-run -a.');
  }

  log(`Launching Playwright smoke suite against ${baseUrl}.`);

  return await new Promise((resolve, reject) => {
    const child = spawn(command, args, {
      cwd: frontendDir,
      env,
      stdio: 'inherit',
    });

    child.on('error', reject);
    child.on('exit', (code, signal) => {
      if (signal) {
        reject(new Error(`Playwright exited via signal ${signal}.`));
        return;
      }
      resolve(code ?? 1);
    });
  });
}

async function main() {
  const baseUrl = resolveBaseUrl();
  const apiBaseUrl = resolveApiBaseUrl();
  const extraArgs = process.argv.slice(2);
  const manageLocalServer = shouldManageLocalServer(baseUrl);
  let localServer = null;
  let localServerFailure = null;
  let cleaningUp = false;

  const cleanup = async () => {
    cleaningUp = true;
    if (!localServer) {
      return;
    }

    const server = localServer;
    localServer = null;

    if (server.exitCode !== null || server.signalCode !== null) {
      return;
    }

    log('Stopping local Next.js dev server.');
    server.kill('SIGTERM');
    await new Promise((resolve) => {
      const timer = setTimeout(() => {
        if (server.exitCode === null && server.signalCode === null) {
          server.kill('SIGKILL');
        }
      }, 5_000);

      server.once('exit', () => {
        clearTimeout(timer);
        resolve();
      });
    });
  };

  process.on('SIGINT', async () => {
    await cleanup();
    process.exit(130);
  });
  process.on('SIGTERM', async () => {
    await cleanup();
    process.exit(143);
  });

  try {
    log(`Resolved app base URL: ${baseUrl}`);
    log(`Resolved API base URL: ${apiBaseUrl}`);

    if (manageLocalServer) {
      await killStaleNextDevProcesses();
      await runNodeScript(cleanScript);
      localServer = startLocalNextServer(baseUrl, apiBaseUrl);

      localServer.once('exit', (code, signal) => {
        if (cleaningUp) {
          return;
        }
        localServerFailure = new EnvironmentError(
          signal
            ? `Local Next.js dev server exited via signal ${signal} before smoke completion.`
            : `Local Next.js dev server exited with code ${code} before smoke completion.`,
        );
        logError(localServerFailure.message);
      });
    } else {
      log(`Using externally managed live app at ${baseUrl}. Local process cleanup is skipped.`);
    }

    await waitForStableFrontend(baseUrl, {
      check() {
        if (localServerFailure) {
          throw localServerFailure;
        }
      },
    });
    if (requireBackendPreflight) {
      await verifyBackendReachability(apiBaseUrl);
    } else {
      log(`Backend preflight is optional for this smoke run. Skipping strict API gate for ${apiBaseUrl}.`);
    }

    const exitCode = await runPlaywright(baseUrl, apiBaseUrl, extraArgs);
    if (exitCode !== 0) {
      logError(`APP FAILURE: Playwright smoke tests failed after environment preflight passed for ${baseUrl}.`);
      await cleanup();
      process.exit(exitCode);
    }

    log('Smoke suite passed with environment preflight satisfied.');
    await cleanup();
  } catch (error) {
    await cleanup();
    if (error instanceof EnvironmentError) {
      logError(`ENVIRONMENT FAILURE: ${error.message}`);
      process.exit(10);
    }
    const message = error instanceof Error ? error.stack || error.message : String(error);
    logError(`Unhandled smoke runner failure: ${message}`);
    process.exit(1);
  }
}

main();
