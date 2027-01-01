import type { Page, Route } from '@playwright/test';
import { api, registerViaApi, uniqueEmail } from './helpers/api';
import { expectGuest, expectLoggedIn, loginViaUi, openProfile, recordRequests } from './helpers/auth';
import { expect, navTo, openApp, test, waitForAppReady } from './helpers/fixtures';

const PASSWORD = 'Secret123';
const SENDER_NAME = 'Анна Офлайн';
const isChatApi = (url: URL) => url.pathname === '/api/chats' || url.pathname.startsWith('/api/chats/');
const abortChatApi = (route: Route) => route.abort();
const chatRow = (page: Page, id: string) => page.locator(`#chatsList [data-chat-id="${id}"]`);

test.describe.configure({ timeout: 120_000 });

async function seedPersonalChat() {
  const [recipient, sender] = await Promise.all([
    registerViaApi(uniqueEmail('offline-recipient'), PASSWORD),
    registerViaApi(uniqueEmail('offline-sender'), PASSWORD, SENDER_NAME),
  ]);
  const { id } = await api<{ id: string }>('/api/chats/personal', {
    method: 'POST', token: sender.access_token, body: { user_id: recipient.user.id },
  });
  return {
    id,
    email: recipient.user.email,
    send: (body: string) => api(`/api/chats/${id}/messages`, {
      method: 'POST', token: sender.access_token, body: { body },
    }),
    unread: async () => (await api<{ personal: number }>('/api/chats/unread', {
      token: recipient.access_token,
    })).personal,
  };
}

async function signIn(page: Page, email: string) {
  await loginViaUi(page, email, PASSWORD);
  await expect(page.locator('#authLoginDialog')).toBeHidden({ timeout: 25_000 });
  await expectLoggedIn(page, email);
}

async function expectNoCachedChat(page: Page, id: string, privateMessage: string) {
  await navTo(page, 'chats');
  const list = page.locator('#chatsList');
  // Wait for the list to settle before asserting there is no data from the old session.
  await expect(list.getByText(/не удалось загрузить чаты|личных чатов пока нет/i)).toBeVisible();
  await expect(chatRow(page, id)).toHaveCount(0);
  await expect(list).not.toContainText(privateMessage);
  await expect(page.locator('#chatsMessages')).not.toContainText(privateMessage);
}

test('cached chat survives a reload with chats unavailable and catches up without duplicates', async ({ page }) => {
  const chat = await seedPersonalChat();
  await chat.send('Встретимся у скал');
  await chat.send('Возьми верёвку');

  await openApp(page);
  await signIn(page, chat.email);
  await navTo(page, 'chats');
  const row = chatRow(page, chat.id);
  await expect(row).toContainText(`${SENDER_NAME}: Возьми верёвку`);
  const bubbles = page.locator('#chatsMessages .chats-bubble');
  const saved = [/Встретимся у скал/, /Возьми верёвку/];
  await row.click();
  await expect(bubbles).toHaveText(saved);
  await expect.poll(chat.unread).toBe(0);

  await page.route(isChatApi, abortChatApi);
  const offlineReceipts = recordRequests(page, `/api/chats/${chat.id}/read`);
  await chat.send('Я уже на месте');
  expect(await chat.unread()).toBe(1);
  // The app shell and auth are still live; only the browser's chats API is unavailable.
  await page.reload({ waitUntil: 'domcontentloaded' });
  await waitForAppReady(page);
  await navTo(page, 'chats');
  await expect(row).toContainText(`${SENDER_NAME}: Возьми верёвку`);
  await row.click();
  await expect(page.locator('#chatsThreadTitle')).toHaveText(SENDER_NAME);
  await expect(bubbles).toHaveText(saved);
  await expect(page.locator('#chatsThreadStatus')).toContainText(/сохранённ/i);
  expect(await chat.unread()).toBe(1);
  expect(offlineReceipts).toHaveLength(0);

  await page.unroute(isChatApi, abortChatApi);
  await expect(bubbles).toHaveText([...saved, /Я уже на месте/], { timeout: 20_000 });
  await expect.poll(chat.unread).toBe(0);
  await expect(bubbles).toHaveText([...saved, /Я уже на месте/]);
});

test('logging out removes offline chat data before another session on the same device', async ({ page }) => {
  const chat = await seedPersonalChat();
  const other = await registerViaApi(uniqueEmail('offline-other'), PASSWORD);
  const privateMessage = 'Код от калитки у скал';
  await chat.send(privateMessage);

  await openApp(page);
  await signIn(page, chat.email);
  await navTo(page, 'chats');
  const row = chatRow(page, chat.id);
  await expect(row).toContainText(privateMessage);
  await row.click();
  await expect(page.locator('#chatsMessages')).toContainText(privateMessage);
  await expect.poll(chat.unread).toBe(0);

  await page.route(isChatApi, abortChatApi);
  await page.locator('#chatsThreadBack').click();
  await expect(row).toContainText(privateMessage);
  await row.click();
  await expect(page.locator('#chatsMessages')).toContainText(privateMessage);
  await expect(page.locator('#chatsThreadStatus')).toContainText(/сохранённ/i);

  await page.locator('#chatsThreadBack').click();
  await openProfile(page);
  await page.locator('#profileLogoutBtn').click();
  await expectGuest(page);
  await page.reload({ waitUntil: 'domcontentloaded' });
  await waitForAppReady(page);

  await signIn(page, chat.email);
  await expectNoCachedChat(page, chat.id, privateMessage);
  // Reload the list from the server without opening the history online.
  await page.unroute(isChatApi, abortChatApi);
  await navTo(page, 'catalog');
  await navTo(page, 'chats');
  await expect(row).toContainText(privateMessage);
  await page.route(isChatApi, abortChatApi);
  await row.click();
  await expect(page.locator('#chatsThreadStatus')).toContainText(/нет сообщений/i);
  await expect(page.locator('#chatsMessages')).not.toContainText(privateMessage);
  await page.locator('#chatsThreadBack').click();
  await openProfile(page);
  await page.locator('#profileLogoutBtn').click();
  await expectGuest(page);

  await signIn(page, other.user.email);
  await expectNoCachedChat(page, chat.id, privateMessage);
});
