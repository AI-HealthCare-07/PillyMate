import { appears, cancelOnHome, doneTab, expect, giveOnBell, giveOnHome, main, onSave, openHome, savedCount, savedGiven, seed, test, todayInKorea, wait } from './helpers.mjs';
import { waiting } from './waiting.mjs';

const NOT_SAVED = '복약 체크를 저장하지 못했어요';
const UNKNOWN = '저장됐는지 확인하지 못했어요';

test('알림창에서 체크한 값이 홈·달력에 같고, 달력에서 고친 지난 기록도 저장된다', async ({ page }) => {
  // 알림창은 약마다 따로 저장해서, 처방이 하나여도 약이 두 개면 교착이 날 수 있어요.
  test.skip(...waiting('dose'));
  const s = await seed();
  const [rx] = s.prescriptions;
  await openHome(page, s);
  await giveOnBell(page, '가온', '아침');
  await expect(doneTab(page, '아침')).toBeVisible();
  await expect.poll(() => savedGiven(rx, '아침')).toBe(true);

  await page.goto('/history');
  await page.getByRole('button', { name: /, 오늘, 일부 먹였어요/ }).click();
  await expect(page.getByText(/^먹였어요 · /)).toHaveCount(1);
  await page.keyboard.press('Escape');

  // 달력에서는 지난 날짜만 고칠 수 있어요. 달이 바뀐 첫날에는 어제가 지난달 칸에 있어요.
  const yesterday = todayInKorea(-1);
  await page.locator(`[data-cal-day="${yesterday}"]`).click();
  await page.getByRole('button', { name: '기록 고치기' }).click();
  await page.getByRole('button', { name: '점심 먹였어요로 바꾸기' }).click();
  await expect.poll(() => savedGiven(rx, '점심', yesterday)).toBe(true);
  await page.getByRole('button', { name: '점심 체크 취소' }).click();
  await expect.poll(() => savedCount(rx, '점심', yesterday)).toBe(0);
  expect(await savedGiven(rx, '아침')).toBe(true);
});

test('저장 전에 끊기면 체크가 되돌아가고 다시 누르라고 안내한다', async ({ page }) => {
  const s = await seed();
  await openHome(page, s);
  await onSave(page, (route) => route.abort());
  await giveOnHome(page, '아침');
  await expect(page.getByText(NOT_SAVED)).toBeVisible();
  await expect(doneTab(page, '아침')).toHaveCount(0);
  expect(await savedCount(s.prescriptions[0], '아침')).toBe(0);
});

/** 서버가 같은 해열 성분 기록이 있다고 되묻는 응답(저장하지 않음) */
const sameIngredient = {
  status: 409,
  json: {
    detail: {
      code: 'SAME_INGREDIENT', message: '', confirm_overlap: 'h1',
      overlaps: [{ source: 'home', name: '집에 있던 해열제', ingredients: ['아세트아미노펜'], taken_at: new Date().toISOString(), checked_by_label: '보호자', slot: null, dose_date: null }],
    },
  },
};

test('같은 성분을 먹인 기록이 있으면 되묻고, 그래도 체크하기를 누르면 저장한다', async ({ page }) => {
  const s = await seed();
  await openHome(page, s);
  const bodies = [];
  await onSave(page, async (route, n) => {
    bodies.push(route.request().postDataJSON());
    if (n === 1) await route.fulfill(sameIngredient);
    else await route.continue();
  });
  await giveOnHome(page, '아침');
  const dialog = page.getByRole('alertdialog', { name: /^집 해열제를 .*에 먹였어요\. 그래도 체크할까요\?$/ });
  await expect(dialog.getByText('집에 있던 해열제')).toBeVisible();
  await dialog.getByRole('button', { name: '그래도 체크하기' }).click();
  await expect(doneTab(page, '아침')).toBeVisible();
  await expect.poll(() => savedGiven(s.prescriptions[0], '아침')).toBe(true);
  expect(bodies[0].check_overlap).toBe(true);
  expect(bodies[1].confirm_overlap).toBe('h1');
});

test('같은 성분 창에서 체크하지 않기를 누르면 체크가 되돌아가고 저장하지 않는다', async ({ page }) => {
  const s = await seed();
  await openHome(page, s);
  await onSave(page, (route) => route.fulfill(sameIngredient));
  await giveOnHome(page, '아침');
  await page.getByRole('alertdialog').getByRole('button', { name: '체크하지 않기' }).click();
  await expect(page.getByRole('alertdialog')).toHaveCount(0);
  await expect(doneTab(page, '아침')).toHaveCount(0);
  expect(await savedCount(s.prescriptions[0], '아침')).toBe(0);
});

test('저장됐는데 응답만 끊기면 저장 실패라고 하지 않는다', async ({ page }) => {
  test.skip(...waiting('dose'));
  const s = await seed();
  await openHome(page, s);
  await onSave(page, async (route) => {
    await route.fetch();
    await route.abort();
  });
  const failed = appears(page, NOT_SAVED, 4_000);
  await giveOnHome(page, '아침');
  expect(await failed).toBe(false);
  await expect(doneTab(page, '아침')).toBeVisible();
  expect(await savedGiven(s.prescriptions[0], '아침')).toBe(true);
});

test('저장됐는지 모르면 다시 먹이라고 하지 않고 확인부터 하라고 안내한다', async ({ page }) => {
  test.skip(...waiting('dose'));
  const s = await seed();
  await openHome(page, s);
  let offline = false;
  await onSave(page, async (route) => {
    await route.fetch();
    offline = true;
    await route.abort();
  });
  await page.route('**/api/v1/children/*/doses', (route) => (offline ? route.abort() : route.continue()));
  await giveOnHome(page, '아침');
  await expect(page.getByText(UNKNOWN)).toBeVisible();
  await expect(page.getByText('다시 눌러 주세요')).toHaveCount(0);
  offline = false;
  await page.unrouteAll({ behavior: 'ignoreErrors' });
  await page.reload();
  await expect(doneTab(page, '아침')).toBeVisible();
});

test('알림창에서 체크하고 홈에서 바로 취소하면, 첫 요청이 늦어도 취소가 남는다', async ({ page }) => {
  test.skip(...waiting('dose'));
  const s = await seed();
  await openHome(page, s);
  await onSave(page, async (route, n) => {
    if (n <= s.prescriptions[0].medication_ids.length) await wait(2_000);
    await route.continue();
  });
  await giveOnBell(page, '가온', '아침');
  await cancelOnHome(page, '아침');
  await page.waitForTimeout(6_000);
  await expect(doneTab(page, '아침')).toHaveCount(0);
  expect(await savedCount(s.prescriptions[0], '아침')).toBe(0);
  await page.reload();
  await expect(main(page)).toContainText('오늘 먹을 약');
  await expect(doneTab(page, '아침')).toHaveCount(0);
});

test('알림창에서 체크하고 홈에서 바로 취소하면, 첫 요청이 늦게 실패해도 취소가 남고 다시 누르라고 하지 않는다', async ({ page }) => {
  test.skip(...waiting('dose'));
  const s = await seed();
  await openHome(page, s);
  await onSave(page, async (route, n) => {
    if (n > s.prescriptions[0].medication_ids.length) return route.continue();
    await wait(2_000);
    return route.abort();
  });
  const failed = appears(page, NOT_SAVED, 6_000);
  await giveOnBell(page, '가온', '아침');
  await cancelOnHome(page, '아침');
  expect(await failed).toBe(false);
  await expect(doneTab(page, '아침')).toHaveCount(0);
  expect(await savedCount(s.prescriptions[0], '아침')).toBe(0);
});

test('처방 두 개 중 하나만 실패하면 그 처방만 되돌아간다', async ({ page }) => {
  test.skip(...waiting('dose')); // 수정 전 서버에서는 동시에 도는 다른 저장과도 교착(1213)이 나 가끔 실패해요
  const s = await seed(2);
  await openHome(page, s);
  const [ok, broken] = s.prescriptions;
  await page.route(`**/api/v1/prescriptions/${broken.id}/doses`, (route) => route.abort());
  await giveOnHome(page, '아침');
  await expect(page.getByText(NOT_SAVED)).toBeVisible();
  const button = page.getByRole('button', { name: /처방 (먹였어요|체크 취소)$/ });
  const pressed = (medicine) => page.getByRole('tabpanel').locator('div').filter({ hasText: medicine }).filter({ has: button }).last().getByRole('button');
  await expect(pressed('뮤코펙트시럽')).toHaveAttribute('aria-pressed', 'true');
  await expect(pressed('가상시럽1')).toHaveAttribute('aria-pressed', 'false');
  await expect.poll(() => savedGiven(ok, '아침')).toBe(true);
  expect(await savedCount(broken, '아침')).toBe(0);
});

test('처방 두 개를 한 번에 체크해도 모두 저장된다', async ({ page }) => {
  // MySQL 교착은 겹치는 순간이 맞아야 나서, 수정 전 코드에서도 가끔 통과할 수 있어요.
  test.skip(...waiting('dose'));
  const s = await seed(2);
  await openHome(page, s);
  const failed = appears(page, NOT_SAVED, 4_000);
  await giveOnHome(page, '아침');
  expect(await failed).toBe(false);
  await expect(doneTab(page, '아침')).toBeVisible();
  for (const rx of s.prescriptions) expect(await savedGiven(rx, '아침')).toBe(true);
});
