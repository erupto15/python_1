import { expect, test } from '@playwright/test';
import { installNetworkStubs, navTo, waitForAppReady } from './helpers/fixtures';

const { BASE_URL, E2E_HOST } = require('../scripts/env');

test.use({
  serviceWorkers: 'allow',
  // Full Chromium is required: chrome-headless-shell ignores the insecure-origin flag.
  channel: 'chromium',
  launchOptions: {
    args: [
      `--host-resolver-rules=MAP ${E2E_HOST} 127.0.0.1`,
      // Playwright uses a custom HTTP hostname; production HTTPS already supports service workers.
      `--unsafely-treat-insecure-origin-as-secure=${BASE_URL}`,
    ],
  },
});

test('opens the chat shell in a new tab offline after a normal online start', async ({ context, page }) => {
  await installNetworkStubs(page);
  await page.goto('/health');
  await page.evaluate(async () => {
    for (const key of ['guidebook-shell-v109', 'guidebook-api-v1', 'guidebook-unrelated']) await caches.open(key);
  });

  await page.goto('/');
  await waitForAppReady(page);
  await expect.poll(() => page.evaluate(() => navigator.serviceWorker.controller?.scriptURL)).toBe(`${BASE_URL}/sw.js`);
  expect((await page.goto('/?source=online-chat'))?.fromServiceWorker()).toBe(true);
  const cached = await page.evaluate(async () => {
    const names = await caches.keys();
    const shell = await caches.open(names.find((name) => /^guidebook-shell-v\d+$/.test(name))!);
    return { names: names.sort(), paths: (await shell.keys()).map((request) => request.url.slice(location.origin.length)).sort() };
  });
  expect(cached.names).toEqual([expect.stringMatching(/^guidebook-shell-v\d+$/), 'guidebook-unrelated']);
  expect(cached.paths).toEqual([
    '/app.js', '/boot.js', '/icons/search-climber.png', '/icons/welcome-crag.jpg', '/index.html', '/map-tiles.js', '/noise.png',
    '/styles.css', '/telegram-web-app.js',
  ]);

  const apiResponse = page.waitForResponse((response) => new URL(response.url()).pathname === '/api/chats');
  await page.evaluate(() => fetch('/api/chats', { headers: { Authorization: 'Bearer e2e-probe' } }).then(() => null));
  expect((await apiResponse).fromServiceWorker()).toBe(false);
  expect((await page.goto('/?code=e2e&state=e2e'))?.fromServiceWorker()).toBe(false);

  await context.route((url) => url.pathname === '/' && url.searchParams.has('status-probe'), async (route) => {
    await route.fulfill({ status: Number(new URL(route.request().url()).searchParams.get('status-probe')), body: 'probe' });
  });
  const serverError = await page.goto('/?status-probe=503');
  expect(serverError?.fromServiceWorker()).toBe(true);
  expect(serverError?.status()).toBe(200);
  await waitForAppReady(page);
  expect((await page.goto('/?status-probe=404'))?.status()).toBe(404);
  await page.close();

  await context.setOffline(true);
  // Block the service worker's own upstream requests too, independently of page-level offline emulation.
  await context.route((url) => url.origin === BASE_URL, (route) => route.abort('internetdisconnected'));
  const offline = await context.newPage();
  const served = new Set<string>();
  offline.on('response', (response) => {
    if (response.fromServiceWorker()) served.add(new URL(response.url()).pathname);
  });
  const home = await offline.goto('/index.html?source=offline-chat', { waitUntil: 'domcontentloaded' });
  expect(home?.fromServiceWorker()).toBe(true);
  expect(home?.status()).toBe(200);
  await waitForAppReady(offline);
  expect([...served]).toEqual(expect.arrayContaining(['/index.html', '/boot.js', '/app.js', '/styles.css', '/map-tiles.js']));
  await navTo(offline, 'chats');
  expect(await offline.evaluate(() => navigator.onLine)).toBe(false);
});
