import type { Page } from '@playwright/test';
import { api, registerViaApi, uniqueEmail } from './helpers/api';
import { loginViaUi, recordRequests } from './helpers/auth';
import { expect, navTo, openApp, shot, test } from './helpers/fixtures';

const PASSWORD = 'Secret123';

async function openChats(page: Page) {
  const email = uniqueEmail('chat');
  const account = await registerViaApi(email, PASSWORD, 'Участник поиска');
  await openApp(page);
  await loginViaUi(page, email, PASSWORD);
  await expect(page.locator('#authLoginDialog')).toBeHidden();
  await navTo(page, 'chats');
  return account;
}

test('main chat search finds a new account and opens its personal chat', async ({ page }, testInfo) => {
  const account = await openChats(page);
  const peerName = `Анна ${account.user.id.slice(0, 8)}`;
  const peer = await registerViaApi(uniqueEmail('peer'), PASSWORD, peerName);
  const eventTitle = `Выезд с ${peerName}`;
  await api('/api/chats/event', { method: 'POST', token: account.access_token, body: { title: eventTitle } });

  const directoryLookups = recordRequests(page, '/api/chats/people', 'GET');
  const opens = recordRequests(page, '/api/chats/personal');
  await expect(page.getByText('Личных чатов пока нет')).toBeVisible();
  await page.getByRole('tab', { name: 'События' }).click();
  const event = page.getByRole('button', { name: new RegExp(eventTitle) });
  await expect(event).toBeVisible();
  expect(directoryLookups).toHaveLength(0);

  const search = page.getByRole('searchbox', { name: 'Поиск чатов и аккаунтов' });
  await search.fill(`  ${peerName}  `);
  await expect(page.getByRole('heading', { name: 'Аккаунты' })).toBeVisible();
  const result = page.locator(`#chatsList [data-person-id="${peer.user.id}"]`);
  await expect(result).toContainText(peerName);
  await expect(event).toBeVisible();
  expect(opens).toHaveLength(0);
  if (testInfo.project.name === 'mobile') await shot(page, testInfo, 'chat-account-search');

  await result.click();
  await expect(page.locator('#chatsThreadTitle')).toHaveText(peerName);
  expect(opens).toHaveLength(1);
  expect(opens[0].postDataJSON()).toEqual({ user_id: peer.user.id });
  await page.locator('#chatsThreadBack').click();
  await expect(page.getByRole('tab', { name: 'Личные' })).toHaveAttribute('aria-selected', 'true');
  await search.fill('');
  await expect(page.locator('#chatsList [data-chat-id]')).toContainText(peerName);
  await expect(page.getByRole('heading', { name: 'Аккаунты' })).toBeHidden();
});

test('a late account response cannot replace results for the current search', async ({ page }) => {
  await openChats(page);
  let releaseOldResponse!: () => void;
  const waitForRelease = new Promise<void>((resolve) => { releaseOldResponse = resolve; });
  await page.route(/\/api\/chats\/people\?/, async (route) => {
    const q = new URL(route.request().url()).searchParams.get('q');
    if (q === 'Старый') await waitForRelease;
    await route.fulfill({ json: [{ id: 'test-account', display_name: `${q} аккаунт` }] });
  });

  const search = page.getByRole('searchbox', { name: 'Поиск чатов и аккаунтов' });
  const request = page.waitForRequest((req) => new URL(req.url()).searchParams.get('q') === 'Старый'
    && new URL(req.url()).pathname === '/api/chats/people');
  const response = page.waitForResponse((res) => new URL(res.url()).searchParams.get('q') === 'Старый'
    && new URL(res.url()).pathname === '/api/chats/people');
  try {
    await search.fill('Старый');
    await request;
    await search.fill('Новый');
    await expect(page.getByRole('button', { name: /Новый аккаунт/ })).toBeVisible();
  } finally {
    releaseOldResponse();
  }
  await (await response).finished();
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  await expect(page.getByRole('button', { name: /Новый аккаунт/ })).toBeVisible();
  await expect(page.getByRole('button', { name: /Старый аккаунт/ })).toHaveCount(0);
});
