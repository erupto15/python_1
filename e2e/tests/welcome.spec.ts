import { test, expect, waitForAppBooted, shot } from './helpers/fixtures';
import { fillRegister, fillLogin } from './helpers/auth';
import { registerViaApi, uniqueEmail } from './helpers/api';

const PASSWORD = 'Secret123';

test('new users see the Russian welcome screen before the catalog', async ({ page }, testInfo) => {
  await page.goto('/');
  await waitForAppBooted(page);

  const welcome = page.locator('#welcomeGate');
  await expect(welcome).toBeVisible();
  await expect(page.locator('#welcomeGate')).toHaveAttribute('aria-label', '6А9А');
  await expect(page.locator('.welcome-gate-logo')).toBeVisible();
  await expect(page.locator('#welcomeGateTitle')).toHaveCount(0);
  await expect(page.locator('.welcome-gate-slide.is-active')).toHaveText('Находите трассы и болдеры рядом с собой');
  await expect(page.locator('#welcomeRegisterBtn')).toHaveText('Регистрация');
  await expect(page.locator('#welcomeLoginBtn')).toHaveText('Войти');
  await expect(page.locator('#appBottomNav')).toBeHidden();
  if (testInfo.project.name === 'mobile') await shot(page, testInfo, 'welcome-gate');

  await page.locator('#welcomeRegisterBtn').click();
  await expect(page.locator('#authRegisterDialog')).toBeVisible();
  await expect(welcome).toBeVisible();
  await page.locator('#authRegisterDialogCloseBtn').click();
  await expect(page.locator('#authRegisterDialog')).toBeHidden();
  await expect(welcome).toBeVisible();

  await page.locator('#welcomeLoginBtn').click();
  await expect(page.locator('#authLoginDialog')).toBeVisible();
  await page.locator('#authLoginDialogCloseBtn').click();
  await expect(welcome).toBeVisible();
});

test('registering from the welcome screen opens the catalog', async ({ page }) => {
  await page.goto('/');
  await waitForAppBooted(page);
  await page.locator('#welcomeRegisterBtn').click();
  const email = uniqueEmail('welcome');
  await fillRegister(page, { email, password: PASSWORD, name: 'Новый скалолаз' });
  await page.locator('#authRegisterSubmitBtn').click();
  await expect(page.locator('#welcomeGate')).toBeHidden();
  await expect(page.locator('#appBottomNav')).toBeVisible();
});

test('logging in from the welcome screen opens the catalog', async ({ page }) => {
  const email = uniqueEmail('welcome-login');
  await registerViaApi(email, PASSWORD, 'Вернувшийся скалолаз');
  await page.goto('/');
  await waitForAppBooted(page);
  await page.locator('#welcomeLoginBtn').click();
  await fillLogin(page, email, PASSWORD);
  await page.locator('#authLoginSubmitBtn').click();
  await expect(page.locator('#welcomeGate')).toBeHidden();
  await expect(page.locator('#appBottomNav')).toBeVisible();
});
