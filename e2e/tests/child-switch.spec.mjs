import { api, doseBody, expect, main, openHome, seed, slots, switchChild, test } from './helpers.mjs';
import { waiting } from './waiting.mjs';

const GAON = '뮤코펙트시럽';
const NARAE = '나래전용시럽';

async function openGuideOfGaon(page) {
  const s = await seed();
  for (const p of [s.prescriptions[0], s.narae_prescription]) expect((await api(`/prescriptions/${p.id}/guide`, s.owner, { method: 'POST' })).ok).toBe(true);
  await openHome(page, s);
  await page.goto('/history?tab=guides');
  await main(page).getByRole('button', { name: /가상의원/ }).first().click();
  await expect(page).toHaveURL(/\/guide$/);
  await expect(main(page)).toContainText(GAON);
  await page.getByRole('button', { name: '나중에 할게요' }).click({ timeout: 2_000 }).catch(() => {});
  return s;
}

test('홈에서 A→B→A로 바꾸면 고른 아이의 약만 보인다', async ({ page }) => {
  await openHome(page, await seed());
  await switchChild(page, '나래');
  await expect(slots(page)).toContainText(NARAE);
  await expect(main(page)).not.toContainText(GAON);
  await switchChild(page, '가온');
  await expect(slots(page)).toContainText(GAON);
  await expect(main(page)).not.toContainText(NARAE);
});

test('가이드를 보다가 A→B→A로 바꿔도 다른 아이의 약이 남지 않는다', async ({ page }) => {
  test.skip(...waiting('guide'));
  await openGuideOfGaon(page);
  await switchChild(page, '나래');
  await expect(main(page)).not.toContainText(GAON);
  await switchChild(page, '가온');
  await expect(main(page)).not.toContainText(NARAE);
  await expect(page).toHaveURL(/tab=guides/);
});

test('이전 아이의 응답이 늦게 와도 바꾼 아이의 화면을 덮지 않는다', async ({ page }) => {
  test.skip(...waiting('guide'));
  const s = await openGuideOfGaon(page);
  // 실제 복약 기록을 변경해 버전 기반 재조회를 발생시키고,
  // 가온의 응답이 늦게 도착해도 나래 화면을 덮지 않는지 확인해요.
  let release;
  const switched = new Promise((resolve) => { release = resolve; });
  let held = 0;
  let arrived = 0;
  await page.route(`**/api/v1/children/${s.children['가온']}/**`, async (route) => {
    const response = await route.fetch();
    held += 1;
    await switched;
    await route.fulfill({ response });
    arrived += 1;
  });
  const rx = s.prescriptions[0];
  try {
    expect((await api(`/prescriptions/${rx.id}/doses`, s.owner, {
      method: 'PUT',
      body: doseBody(s, rx, '아침', true),
    })).ok).toBe(true);

    await expect.poll(() => held, { timeout: 15_000 }).toBeGreaterThan(0);
    const before = held;
    await switchChild(page, '나래');
    await expect(main(page)).not.toContainText(GAON);
    expect(arrived).toBe(0);
    release();
    await expect.poll(() => arrived).toBeGreaterThanOrEqual(before);
  } finally {
    release();
  }
  await page.waitForTimeout(1_000); // 늦게 온 응답이 화면에 반영될 시간
  await expect(main(page)).not.toContainText(GAON);
  await expect(page.getByRole('button', { name: '아이 바꾸기, 지금은 나래' })).toBeVisible();
});
