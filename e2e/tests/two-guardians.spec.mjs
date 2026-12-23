import { api, cancelOnHome, collectErrors, doneTab, doseBody, expect, giveOnHome, main, onSave, openHome, savedGiven, seed, slotTab, test, wait } from './helpers.mjs';
import { waiting } from './waiting.mjs';

/** 주보호자·부보호자 브라우저 두 개. 실패하면 둘 다 화면을 남겨요. */
async function twoGuardians(browser, info, run) {
  const s = await seed();
  const pages = await Promise.all([s.owner, s.helper].map(async (account) => {
    const page = await (await browser.newContext()).newPage();
    collectErrors(page);
    await openHome(page, s, account);
    return page;
  }));
  try {
    await run(s, ...pages);
  } finally {
    for (const [i, page] of pages.entries()) {
      if (info.errors.length || info.status === 'timedOut') await info.attach(i ? '부보호자 화면' : '주보호자 화면', { body: await page.screenshot(), contentType: 'image/png' });
      await page.context().close();
    }
  }
}

test('한 보호자의 체크와 취소가 새로고침 없이 다른 보호자 화면에 나온다', async ({ browser }, info) => {
  test.skip(...waiting('dose'));
  await twoGuardians(browser, info, async (s, a, b) => {
    await giveOnHome(a, '아침');
    await expect(doneTab(b, '아침')).toBeVisible({ timeout: 7_000 });
    await cancelOnHome(b, '아침');
    await expect(doneTab(a, '아침')).toHaveCount(0, { timeout: 7_000 });
    expect(await savedGiven(s.prescriptions[0], '아침')).toBe(false);
  });
});

test('체크와 취소가 엇갈려도 두 화면과 저장된 값이 같아진다', async ({ browser }, info) => {
  test.skip(...waiting('dose'));
  await twoGuardians(browser, info, async (s, a, b) => {
    await onSave(a, async (route) => {
      await wait(1_500);
      await route.continue();
    });
    await giveOnHome(a, '아침');
    await giveOnHome(b, '아침');
    await cancelOnHome(b, '아침');
    await wait(8_000);
    const saved = await savedGiven(s.prescriptions[0], '아침');
    for (const page of [a, b]) await expect(doneTab(page, '아침')).toHaveCount(saved ? 1 : 0);
  });
});

test('10초 끊긴 동안 바뀐 기록이 다시 연결되면 나온다', async ({ browser }, info) => {
  test.skip(...waiting('dose'));
  await twoGuardians(browser, info, async (s, a, b) => {
    await b.context().setOffline(true);
    await giveOnHome(a, '아침');
    await expect(doneTab(a, '아침')).toBeVisible();
    await giveOnHome(a, '점심').catch(() => api(`/prescriptions/${s.prescriptions[0].id}/doses`, s.owner, { method: 'PUT', body: doseBody(s, s.prescriptions[0], '점심', true) }));
    await wait(10_000);
    await expect(doneTab(b, '아침')).toHaveCount(0);
    await b.context().setOffline(false);
    await expect(doneTab(b, '아침')).toBeVisible({ timeout: 7_000 });
    await expect(doneTab(b, '점심')).toBeVisible();
  });
});

test('조회 하나가 응답 없이 매달려도 다음 조회로 다른 보호자의 체크가 나온다', async ({ browser }, info) => {
  test.skip(...waiting('dose'));
  await twoGuardians(browser, info, async (s, a, b) => {
    let held = 0;
    await b.route('**/api/v1/children/*/doses', (route) => { held += 1; return held === 1 ? undefined : route.continue(); });
    await expect.poll(() => held, { timeout: 8_000 }).toBe(1);
    await giveOnHome(a, '아침');
    await expect(doneTab(b, '아침')).toBeVisible({ timeout: 18_000 }); // 10초 뒤 포기하고 다음 5초 차례에 받아요
  });
});

test('공유를 해제하면 조회와 저장이 바로 막힌다', async () => {
  const s = await seed();
  const [rx] = s.prescriptions;
  expect((await api(`/caregivers/${s.helper.id}`, s.owner, { method: 'DELETE' })).ok).toBe(true);
  expect((await api(`/children/${s.children['가온']}/doses`, s.helper)).status).toBe(404);
  expect((await api(`/prescriptions/${rx.id}`, s.helper)).status).toBe(404);
  expect((await api(`/prescriptions/${rx.id}/doses`, s.helper, { method: 'PUT', body: doseBody(s, rx, '아침', true) })).status).toBe(404);
  expect(await savedGiven(rx, '아침')).toBe(false);
});

test('공유를 해제하면 부보호자 화면에서 아이의 약이 사라진다', async ({ browser }, info) => {
  test.skip(...waiting('dose'));
  await twoGuardians(browser, info, async (s, _a, b) => {
    await expect(slotTab(b, '아침')).toBeVisible();
    expect((await api(`/caregivers/${s.helper.id}`, s.owner, { method: 'DELETE' })).ok).toBe(true);
    await expect(main(b)).not.toContainText('뮤코펙트시럽', { timeout: 8_000 });
    expect(await savedGiven(s.prescriptions[0], '아침')).toBe(false);
  });
});

test('화면을 가리거나 기록을 쓰지 않는 화면으로 가면 5초 조회를 멈춘다', async ({ page }) => {
  test.skip(...waiting('dose'));
  await openHome(page, await seed());
  let reads = 0;
  page.on('request', (r) => { if (r.method() === 'GET' && r.url().endsWith('/doses')) reads += 1; });
  await page.waitForTimeout(11_000);
  expect(reads).toBeGreaterThan(0);
  await page.evaluate(() => Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' }));
  await page.waitForTimeout(500);
  reads = 0;
  await page.waitForTimeout(11_000);
  expect(reads).toBe(0);
  await page.evaluate(() => { delete document.visibilityState; });
  await page.getByRole('navigation', { name: '주요 메뉴' }).getByRole('button', { name: '처방 올리기' }).click();
  await expect(page).toHaveURL(/\/upload$/);
  await page.waitForTimeout(500);
  reads = 0;
  await page.waitForTimeout(11_000);
  expect(reads).toBe(0);
});
