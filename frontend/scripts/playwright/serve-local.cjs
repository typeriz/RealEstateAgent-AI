const { spawn } = require('child_process');
const path = require('path');

const {
  resolveApiBaseUrl,
  resolveBaseUrl,
  resolveListenHost,
  resolvePort,
} = require('./harness.cjs');

const frontendDir = path.resolve(__dirname, '..', '..');
const cleanScript = path.join(frontendDir, 'scripts', 'clean-next-dev.mjs');
const nextBin = path.join(frontendDir, 'node_modules', 'next', 'dist', 'bin', 'next');

function runNodeScript(scriptPath, args = [], extraEnv = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(process.execPath, [scriptPath, ...args], {
      cwd: frontendDir,
      env: { ...process.env, ...extraEnv },
      stdio: 'inherit',
    });

    child.on('exit', (code, signal) => {
      if (signal) {
        reject(new Error(`Process ${scriptPath} exited via signal ${signal}.`));
        return;
      }
      if (code !== 0) {
        reject(new Error(`Process ${scriptPath} exited with code ${code}.`));
        return;
      }
      resolve();
    });
    child.on('error', reject);
  });
}

async function main() {
  const host = resolveListenHost();
  const port = String(resolvePort());
  const baseUrl = resolveBaseUrl();
  const apiBaseUrl = resolveApiBaseUrl();
  const env = {
    NEXT_TELEMETRY_DISABLED: '1',
    CI: process.env.CI || '1',
    NEXT_PUBLIC_APP_URL: baseUrl,
    NEXT_PUBLIC_API_URL: apiBaseUrl,
  };

  console.log(`Starting deterministic Playwright frontend at ${baseUrl}`);
  console.log(`Using API base URL ${apiBaseUrl}`);

  await runNodeScript(cleanScript, [], env);

  const server = spawn(process.execPath, [nextBin, 'dev', '-H', host, '-p', port], {
    cwd: frontendDir,
    env: { ...process.env, ...env },
    stdio: 'inherit',
  });
  let shuttingDown = false;

  const forwardSignal = (signal) => {
    shuttingDown = true;
    if (!server.killed) {
      server.kill(signal);
    }
  };

  process.on('SIGINT', forwardSignal);
  process.on('SIGTERM', forwardSignal);

  server.on('exit', (code, signal) => {
    if (signal) {
      process.kill(process.pid, signal);
      return;
    }
    if (!shuttingDown && code === 0) {
      console.error('Next.js exited before the Playwright harness became usable.');
      process.exit(1);
      return;
    }
    process.exit(code ?? 1);
  });

  server.on('error', (error) => {
    console.error(error);
    process.exit(1);
  });
}

main().catch((error) => {
  console.error(error instanceof Error ? error.message : error);
  process.exit(1);
});
