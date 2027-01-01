import type { Locator, Page } from '@playwright/test';
import { api, registerViaApi, uniqueEmail } from './helpers/api';
import { expectLoggedIn, loginViaUi } from './helpers/auth';
import { expect, navTo, openApp, shot, test, waitForAppReady } from './helpers/fixtures';

const PASSWORD = 'Secret123';
const SENDER_NAME = 'Анна Соколова';
const MESSAGES = ['Встретимся у скал в субботу', 'Возьми верёвку на выезд'];
const isChatApi = (url: URL) => url.pathname === '/api/chats' || url.pathname.startsWith('/api/chats/');

type Message = { id: number; body: string };
const chatList = (page: Page) => page.locator('#chatsList');
const chatRow = (page: Page, id: string) => chatList(page).locator(`[data-chat-id="${id}"]`);
const rowActions = (page: Page, id: string) => chatList(page).locator(`button[data-chat-actions="${id}"]`);
const confirmation = (page: Page) => page.locator('dialog#chatsCacheDialog');
const cacheStatus = (page: Page) => page.locator('#chatsCacheStatus');
const bubbles = (page: Page) => page.locator('#chatsMessages .chats-bubble');
const threadStatus = (page: Page) => page.locator('#chatsThreadStatus');

async function seedChat(recipientId: string, senderName: string, messages: string[]) {
  const sender = await registerViaApi(uniqueEmail('cache-sender'), PASSWORD, senderName);
  const { id } = await api<{ id: string }>('/api/chats/personal', {
    method: 'POST', token: sender.access_token, body: { user_id: recipientId },
  });
  const messagesApi = `/api/chats/${id}/messages`;
  const seeded: Message[] = [];
  for (const body of messages) {
    const message = await api<Message>(messagesApi, { method: 'POST', token: sender.access_token, body: { body } });
    seeded.push({ id: message.id, body });
  }
  return { id, sender, messagesApi, seeded };
}

async function openChats(page: Page, email: string) {
  await openApp(page);
  await loginViaUi(page, email, PASSWORD);
  await expect(page.locator('#authLoginDialog')).toBeHidden();
  await expectLoggedIn(page, email);
  await navTo(page, 'chats');
}

async function openActions(page: Page, button: Locator) {
  await button.click();
  const menu = page.locator('dialog#chatsActionsDialog');
  await expect(menu).toBeVisible();
  const remove = menu.getByRole('button', { name: 'Удалить чат', exact: true });
  const clear = menu.getByRole('button', { name: 'Очистить кэш', exact: true });
  await expect(remove).toBeVisible();
  await expect(clear).toBeVisible();
  return { menu, remove, clear };
}

async function reloadChatList(page: Page) {
  await page.reload({ waitUntil: 'domcontentloaded' });
  await waitForAppReady(page);
  await navTo(page, 'chats');
}

async function expectServerHistory(path: string, token: string, seeded: Message[]) {
  const messages = await api<Message[]>(path, { token });
  expect(messages.map(({ id, body }) => ({ id, body }))).toEqual(seeded);
}

// An absent row alone cannot prove the archived messages were removed: the UI can no longer open it.
function cachedMessageCount(page: Page, userId: string, threadId: string) {
  return page.evaluate(({ userId, threadId }) => new Promise<number>((resolve, reject) => {
    const request = indexedDB.open('6a9a-chat-cache');
    request.onerror = () => reject(request.error);
    request.onsuccess = () => {
      const db = request.result;
      try {
        const tx = db.transaction('messages', 'readonly');
        const range = IDBKeyRange.bound([userId, threadId], [userId, threadId, []], false, true);
        const count = tx.objectStore('messages').count(range);
        tx.oncomplete = () => resolve(count.result);
        tx.onabort = () => reject(tx.error);
      } catch (error) {
        reject(error);
      } finally {
        db.close();
      }
    };
  }), { userId, threadId });
}

test('clearing the cache removes chat messages and later messages still save automatically', async ({ page }, testInfo) => {
  const recipient = await registerViaApi(uniqueEmail('cache-recipient'), PASSWORD, 'Михаил Орлов');
  const { id, messagesApi, seeded } = await seedChat(recipient.user.id, SENDER_NAME, MESSAGES);
  const row = chatRow(page, id);
  const preview = row.locator('.chats-preview');
  const expectedBubbles = MESSAGES.map((body) => new RegExp(`${body}$`));
  const dialog = confirmation(page);

  await test.step('Cache the list and message history while online', async () => {
    await openChats(page, recipient.user.email);
    await expect(preview).toHaveText(`${SENDER_NAME}: ${MESSAGES[1]}`);
    await row.click();
    await expect(bubbles(page)).toHaveText(expectedBubbles);
    await page.locator('#chatsThreadBack').click();
    await expect(preview).toHaveText(`${SENDER_NAME}: ${MESSAGES[1]}`);
    const header = page.locator('#chats .chats-head');
    await expect(header.locator('button')).toHaveText(['+ Создать']);
    await expect(rowActions(page, id)).toBeVisible();
    await expect(rowActions(page, id).locator('svg')).toBeVisible();
    if (testInfo.project.name === 'mobile') await shot(page, testInfo, 'chat-management-buttons');
  });

  // Keep the app shell and auth online, but deny chats API requests from the page.
  await page.route(isChatApi, (route) => route.abort());

  await test.step('Cancel and read the cached conversation after an offline reload', async () => {
    const { menu, clear } = await openActions(page, rowActions(page, id));
    await clear.click();
    await expect(menu).toBeHidden();
    await expect(dialog).toHaveJSProperty('open', true);
    await expect(dialog).toBeVisible();
    if (testInfo.project.name === 'mobile') await shot(page, testInfo, 'chat-cache-clear-dialog');
    await dialog.getByRole('button', { name: 'Отмена', exact: true }).click();
    await expect(dialog).toBeHidden();

    await reloadChatList(page);
    await expect(preview).toHaveText(`${SENDER_NAME}: ${MESSAGES[1]}`);
    await row.click();
    await expect(threadStatus(page)).toContainText(/сохранённые сообщения/i);
    await expect(bubbles(page)).toHaveText(expectedBubbles);
    await page.locator('#chatsThreadBack').click();
    await expect(preview).toHaveText(`${SENDER_NAME}: ${MESSAGES[1]}`);
  });

  await test.step('Clear while online and verify the offline history is gone', async () => {
    await page.unroute(isChatApi);
    await reloadChatList(page);
    await expect(preview).toHaveText(`${SENDER_NAME}: ${MESSAGES[1]}`);
    const { clear } = await openActions(page, rowActions(page, id));
    await clear.click();
    await dialog.getByRole('button', { name: 'Очистить', exact: true }).click();
    await expect(dialog).toBeHidden();
    await expect(cacheStatus(page)).toContainText('Кэш сообщений очищен');

    await page.route(isChatApi, (route) => route.abort());
    await reloadChatList(page);
    await expect(preview).toHaveText('Нет сообщений');
    await row.click();
    await expect(bubbles(page)).toHaveCount(0);
  });

  await test.step('Opening the chat online still shows an empty conversation', async () => {
    await expectServerHistory(messagesApi, recipient.access_token, seeded);
    await page.unroute(isChatApi);
    await expect(bubbles(page)).toHaveCount(0);
    await reloadChatList(page);
    await expect(preview).toHaveText('Нет сообщений');
    await row.click();
    await expect(bubbles(page)).toHaveCount(0);
    await page.locator('#chatsThreadBack').click();
    const { menu, clear } = await openActions(page, rowActions(page, id));
    await expect(menu.getByRole('button', { name: 'Сохранять офлайн', exact: true })).toHaveCount(0);
    await expect(clear).toBeVisible();
    await menu.getByRole('button', { name: 'Отмена', exact: true }).click();

    await page.route(isChatApi, (route) => route.abort());
    await reloadChatList(page);
    await expect(preview).toHaveText('Нет сообщений');
    await row.click();
    await expect(bubbles(page)).toHaveCount(0);
    await expect.poll(() => cachedMessageCount(page, recipient.user.id, id)).toBe(0);
  });

  await test.step('A new message appears and is cached automatically', async () => {
    await page.unroute(isChatApi);
    await page.locator('#chatsThreadBack').click();
    const next = 'Новая точка сбора у парковки';
    await api(messagesApi, { method: 'POST', token: (await api<{ access_token: string }>('/api/auth/login', {
      method: 'POST', body: { email: recipient.user.email, password: PASSWORD },
    })).access_token, body: { body: next } });
    await reloadChatList(page);
    await expect(preview).toHaveText(`Вы: ${next}`);
    await row.click();
    await expect(bubbles(page)).toHaveCount(1);
    await expect(bubbles(page).first()).toContainText(next);
    await expect.poll(() => cachedMessageCount(page, recipient.user.id, id)).toBe(1);

    await page.route(isChatApi, (route) => route.abort());
    await reloadChatList(page);
    await expect(preview).toHaveText(`Вы: ${next}`);
    await row.click();
    await expect(threadStatus(page)).toContainText(/сохранённые сообщения/i);
    await expect(bubbles(page)).toHaveCount(1);
    await expect(bubbles(page).first()).toContainText(next);
  });
});

test('a chat row clears only its own cached preview and history', async ({ page }, testInfo) => {
  const recipient = await registerViaApi(uniqueEmail('cache-recipient'), PASSWORD, 'Михаил Орлов');
  const otherMessage = 'Ключи от домика у дежурного';
  const target = await seedChat(recipient.user.id, SENDER_NAME, MESSAGES);
  const other = await seedChat(recipient.user.id, 'Ирина Волкова', [otherMessage]);
  const targetRow = chatRow(page, target.id);
  const otherRow = chatRow(page, other.id);
  const dialog = confirmation(page);

  await test.step('Save two conversations and verify the target is cached offline', async () => {
    await openChats(page, recipient.user.email);
    for (const [row, message] of [[targetRow, MESSAGES[1]], [otherRow, otherMessage]] as const) {
      await expect(row).toContainText(message);
      await row.click();
      await expect(bubbles(page).last()).toContainText(message);
      await page.locator('#chatsThreadBack').click();
    }

    await page.route(isChatApi, (route) => route.abort());
    await reloadChatList(page);
    await expect(targetRow).toContainText(MESSAGES[1]);
    await expect(otherRow).toContainText(otherMessage);
    await expect.poll(() => cachedMessageCount(page, recipient.user.id, target.id)).toBe(target.seeded.length);
  });

  await test.step('Clear from the row menu and reload without the chats API', async () => {
    const { menu, clear } = await openActions(page, rowActions(page, target.id));
    if (testInfo.project.name === 'mobile') await shot(page, testInfo, 'chat-row-actions');
    await clear.click();
    await expect(menu).toBeHidden();
    await expect(dialog).toBeVisible();
    await dialog.getByRole('button', { name: 'Очистить', exact: true }).click();
    await expect(dialog).toBeHidden();
    await expect(cacheStatus(page)).toContainText(/кэш.*очищен/i);

    await reloadChatList(page);
    await expect(otherRow).toContainText(otherMessage);
    // The target may still be listed by name, but its old preview is private offline data too.
    await expect(chatList(page)).not.toContainText(MESSAGES[1]);
    await expect.poll(() => cachedMessageCount(page, recipient.user.id, target.id)).toBe(0);
    await otherRow.click();
    await expect(threadStatus(page)).toContainText(/сохранённые сообщения/i);
    await expect(bubbles(page)).toHaveCount(1);
    await expect(bubbles(page).first()).toContainText(otherMessage);
    await expectServerHistory(target.messagesApi, recipient.access_token, target.seeded);
  });
});

test('deleting a selected chat removes its offline cache but keeps the other participant’s history', async ({ page }, testInfo) => {
  test.setTimeout(120_000);
  const recipient = await registerViaApi(uniqueEmail('cache-recipient'), PASSWORD, 'Михаил Орлов');
  const target = await seedChat(recipient.user.id, SENDER_NAME, MESSAGES);
  const row = chatRow(page, target.id);
  const dialog = confirmation(page);
  const confirmDelete = dialog.getByRole('button', { name: 'Удалить', exact: true });
  const cancel = dialog.getByRole('button', { name: 'Отмена', exact: true });

  await openChats(page, recipient.user.email);
  await expect(row).toContainText(MESSAGES[1]);
  await row.click();
  await expect(bubbles(page)).toHaveCount(MESSAGES.length);
  await expect(bubbles(page).last()).toContainText(MESSAGES[1]);
  await page.locator('#chatsThreadBack').click();
  await expect.poll(() => cachedMessageCount(page, recipient.user.id, target.id)).toBe(target.seeded.length);

  await test.step('Cancel deletion from the row menu and keep the cached chat', async () => {
    const { menu, remove } = await openActions(page, rowActions(page, target.id));
    await remove.click();
    await expect(menu).toBeHidden();
    await expect(confirmDelete).toBeVisible();
    await cancel.click();
    await expect(dialog).toBeHidden();

    await expect(row).toContainText(MESSAGES[1]);
    await expect.poll(() => cachedMessageCount(page, recipient.user.id, target.id)).toBe(target.seeded.length);
  });

  await test.step('Confirm deletion from the row menu and verify cache and server state', async () => {
    const { menu, remove } = await openActions(page, rowActions(page, target.id));
    await remove.click();
    await expect(menu).toBeHidden();
    await expect(confirmDelete).toBeVisible();
    if (testInfo.project.name === 'mobile') await shot(page, testInfo, 'chat-delete-confirmation');

    // Wait for the real endpoint, then block all chat requests to rule out a fresh server list.
    const [response] = await Promise.all([
      page.waitForResponse((response) =>
        response.request().method() === 'DELETE' && new URL(response.url()).pathname === `/api/chats/${target.id}`,
      ),
      confirmDelete.click(),
    ]);
    expect(response.ok()).toBe(true);
    await expect(dialog).toBeHidden();
    await expect(cacheStatus(page)).toContainText(/чат.*удал[её]н/i);

    await page.route(isChatApi, (route) => route.abort());
    await reloadChatList(page);
    await expect(chatList(page).getByText(/сохранённые чаты|не удалось загрузить чаты|личных чатов пока нет/i)).toBeVisible();
    await expect(row).toHaveCount(0);
    await expect(chatList(page)).not.toContainText(MESSAGES[1]);
    await expect.poll(() => cachedMessageCount(page, recipient.user.id, target.id)).toBe(0);

    const [recipientList, senderList] = await Promise.all([
      api<{ id: string }[]>('/api/chats', { token: recipient.access_token }),
      api<{ id: string }[]>('/api/chats', { token: target.sender.access_token }),
    ]);
    expect(recipientList.map(({ id }) => id)).not.toContain(target.id);
    expect(senderList.map(({ id }) => id)).toContain(target.id);
    await expectServerHistory(target.messagesApi, target.sender.access_token, target.seeded);
  });
});
