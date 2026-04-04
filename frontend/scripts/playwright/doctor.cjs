const {
  resolveApiBaseUrl,
  resolveBaseUrl,
  resolveBrowserExecutablePath,
  resolveListenHost,
  resolvePort,
} = require('./harness.cjs');

function main() {
  const browserPath = resolveBrowserExecutablePath();
  const listenHost = resolveListenHost();
  const port = resolvePort();
  const baseUrl = resolveBaseUrl();
  const apiBaseUrl = resolveApiBaseUrl();

  console.log(`Playwright browser: ${browserPath}`);
  console.log(`Playwright listen host: ${listenHost}`);
  console.log(`Playwright port: ${port}`);
  console.log(`Playwright base URL: ${baseUrl}`);
  console.log(`Playwright API URL: ${apiBaseUrl}`);
}

main();
