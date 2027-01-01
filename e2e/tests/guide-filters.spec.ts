import { SEED } from './helpers/data';
import { expect, openApp, shot, test } from './helpers/fixtures';

test('filter descriptions open and close with their area or sector', async ({ page }, testInfo) => {
  await openApp(page);
  await page.getByRole('button', { name: 'Меню', exact: true }).click();
  await page.locator('#appMenuFiltersBtn').click();

  const places = page.locator('#guideFilterPlaces');
  const area = places.getByRole('button', { name: SEED.areaAlpha.name, exact: true });
  const sector = places.getByRole('button', { name: SEED.sectorMixed.name, exact: true });
  const areaDesc = places.getByText(SEED.areaAlpha.description, { exact: true });
  const sectorDesc = places.getByText(SEED.sectorMixed.description, { exact: true });

  await expect(area).toHaveAttribute('aria-expanded', 'false');
  await expect(areaDesc).toBeHidden();
  await expect(sector).toBeHidden();

  await area.click();
  await expect(area).toHaveAttribute('aria-expanded', 'true');
  await expect(areaDesc).toBeVisible();
  await expect(sectorDesc).toBeHidden();

  await sector.click();
  await expect(sector).toHaveAttribute('aria-expanded', 'true');
  await expect(sectorDesc).toBeVisible();
  await expect(places.getByText(SEED.routeBlue.name, { exact: true })).toBeVisible();

  await sector.press('Enter');
  await expect(sector).toBeFocused();
  await expect(sectorDesc).toBeHidden();
  await expect(areaDesc).toBeVisible();

  await area.click();
  await expect(area).toHaveAttribute('aria-expanded', 'false');
  await expect(areaDesc).toBeHidden();
  await expect(sector).toBeHidden();

  if (testInfo.project.name === 'mobile') await shot(page, testInfo, 'guide-filters-collapsed');
});
