const { spawn } = require('child_process');
const path = require('path');

const frontendDir = path.resolve(__dirname, '..', '..');
const cleanScript = path.join(frontendDir, 'scripts', 'clean-next-dev.mjs');
const doctorScript = path.join(frontendDir, 'scripts', 'playwright', 'doctor.cjs');
const playwrightCli = path.join(frontendDir, 'node_modules', 'playwright', 'cli.js');
const fallbackPort = String(3100 + Math.floor(Math.random() * 400));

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
  const extraArgs = process.argv.slice(2);
  const runEnv = {
    PLAYWRIGHT_PORT: process.env.PLAYWRIGHT_PORT || fallbackPort,
    PLAYWRIGHT_REUSE_EXISTING_SERVER: '0',
  };

  await runNodeScript(cleanScript, [], runEnv);
  await runNodeScript(doctorScript, [], runEnv);
  await runNodeScript(playwrightCli, ['test', '--config=playwright.config.js', ...extraArgs], {
    ...runEnv,
  });
}

main().catch((error) => {
  console.error(error instanceof Error ? error.message : error);
  process.exit(1);
});
