import { api, cancelOnHome, collectErrors, doneTab, doseBody, expect, giveOnHome, main, onSave, openHome, savedCount, seed, slotTab, test, wait } from './helpers.mjs';
import { waiting } from './waiting.mjs';

/** 주보호자·부보호자 브라우저 두 개. 실패하면 누구 것인지 이름을 붙여 화면과 화면 오류 기록을 남겨요. */
async function twoGuardians(browser, info, run) {
  const s = await seed();
  const logs = [];
  const pages = await Promise.all([s.owner, s.helper].map(async (account, i) => {
    const page = await (await browser.newContext()).newPage();
    logs[i] = collectErrors(page);
    await openHome(page, s, account);
    return page;
  }));
  try {
    await run(s, ...pages);
  } catch (error) {
    for (const [i, page] of pages.entries()) {
      const who = i ? '부보호자' : '주보호자';
      await info.attach(`${who} 화면 오류 기록`, { body: logs[i].join('\n') || '오류 없음', contentType: 'text/plain' });
      const body = await page.screenshot().catch(() => null); // 화면을 못 찍어도 원래 실패를 그대로 알려요
      if (body) await info.attach(`${who} 화면`, { body, contentType: 'image/png' });
    }
    throw error;
  } finally {
    for (const page of pages) await page.context().close();
  }
}

test('다른 보호자 기록은 부보호자에게 취소 버튼이 없고 본인 기록은 동기화된다', async ({ browser }, info) => {
  test.skip(...waiting('dose'));
  await twoGuardians(browser, info, async (s, a, b) => {
    const [rx] = s.prescriptions;
    await giveOnHome(a, '아침');
    await expect(doneTab(b, '아침')).toBeVisible({ timeout: 7_000 });
    await slotTab(b, '아침').click();
    await expect(b.getByRole('tabpanel').getByRole('button', { name: /체크.*취소/ })).toHaveCount(0);
    await expect(b.getByRole('tabpanel').getByText('다른 분이 남긴 기록은 여기서 취소할 수 없어요. 주보호자에게 말해 주세요.', { exact: true })).toBeVisible();
    const denied = await api(`/prescriptions/${rx.id}/doses`, s.helper, {
      method: 'PUT', body: doseBody(s, rx, '아침', false),
    });
    expect(denied.status).toBe(403);
    expect(await savedCount(rx, '아침')).toBe(rx.medication_ids.length);
    await cancelOnHome(a, '아침');
    await expect(doneTab(b, '아침')).toHaveCount(0, { timeout: 7_000 });

    let release;
    const gate = new Promise((resolve) => { release = resolve; });
    await onSave(b, async (route, n) => {
      if (n === 1) await gate;
      await route.continue();
    });
    try {
      await giveOnHome(b, '아침');
      await expect(doneTab(b, '아침')).toBeVisible();
      const panel = b.getByRole('tabpanel');
      await expect(panel.getByRole('heading', { name: /아침 약 다/ })).toBeVisible();
      await expect(panel.getByText('다른 분이 남긴 기록은 여기서 취소할 수 없어요. 주보호자에게 말해 주세요.', { exact: true })).toHaveCount(0);
    } finally {
      release();
    }
    await expect(doneTab(a, '아침')).toBeVisible({ timeout: 7_000 });
    await cancelOnHome(b, '아침');
    await expect(doneTab(a, '아침')).toHaveCount(0, { timeout: 7_000 });
    expect(await savedCount(rx, '아침')).toBe(0);
  });
});

test('부보호자가 지난 기록을 저장하는 동안 기록 고치기 화면을 유지한다', async ({ browser }, info) => {
  test.skip(...waiting('dose'));
  await twoGuardians(browser, info, async (s, a, b) => {
    const [rx] = s.prescriptions;
    const yesterday = new Date(Date.parse(s.today) - 86_400_000).toISOString().slice(0, 10);
    const response = await api(`/prescriptions/${rx.id}/doses`, s.owner, {
      method: 'PUT',
      body: JSON.stringify({
        dose_date: yesterday,
        items: ['아침', '저녁'].flatMap((slot) =>
          rx.medication_ids.map((id) => ({ medication_id: id, slot, is_taken: true }))),
      }),
    });
    expect(response.status).toBe(200);
    await b.goto('/history');
    await b.locator(`[data-cal-day="${yesterday}"]`).click();
    await b.getByRole('button', { name: '기록 고치기' }).click();
    let release;
    let held = false;
    const gate = new Promise((resolve) => { release = resolve; });
    await onSave(b, async (route, n) => {
      if (n === 1) {
        held = true;
        await gate;
      }
      await route.continue();
    });
    const give = b.getByRole('button', { name: '점심 먹였어요로 바꾸기', exact: true });
    try {
      await give.click();
      await expect.poll(() => held).toBe(true);
      await expect(give).toHaveCount(0);
      await expect(b.getByRole('button', { name: '완료', exact: true })).toBeVisible();
    } finally {
      release();
    }
    const cancel = b.getByRole('button', { name: '점심 체크 취소', exact: true });
    await expect(cancel).toBeEnabled();
    await cancel.click();
    await expect.poll(() => savedCount(rx, '점심', yesterday)).toBe(0);
    for (const slot of ['아침', '저녁']) {
      expect(await savedCount(rx, slot, yesterday)).toBe(rx.medication_ids.length);
    }
  });
});

test('한 처방에 두 보호자의 체크가 섞이면 부보호자 본인 체크만 취소한다', async ({ browser }, info) => {
  test.skip(...waiting('dose'));
  await twoGuardians(browser, info, async (s, a, b) => {
    const [rx] = s.prescriptions;
    for (const [i, account] of [s.owner, s.helper].entries()) {
      const response = await api(`/prescriptions/${rx.id}/doses`, account, {
        method: 'PUT',
        body: JSON.stringify({ dose_date: s.today, items: [{ medication_id: rx.medication_ids[i], slot: '아침', is_taken: true }] }),
      });
      expect(response.status).toBe(200);
    }
    await expect(doneTab(b, '아침')).toBeVisible({ timeout: 8_000 });
    await slotTab(b, '아침').click();
    const panel = b.getByRole('tabpanel');
    await expect(panel.getByRole('button', { name: '전체 체크 취소' })).toHaveCount(0);
    await panel.getByRole('button', { name: '취소 가능한 체크만 취소' }).click();
    await expect.poll(() => savedCount(rx, '아침')).toBe(1);
    await expect(doneTab(a, '아침')).toHaveCount(0, { timeout: 8_000 });
    const rows = await (await api(`/children/${s.children['가온']}/doses`, s.helper)).json();
    expect(rows.filter((row) => row.is_taken).map((row) => row.medication_id)).toEqual([rx.medication_ids[0]]);
    expect(rows.find((row) => row.is_taken).can_cancel).toBe(false);
    await slotTab(a, '아침').click();
    await a.getByRole('tabpanel').getByRole('button', { name: '취소 가능한 체크만 취소' }).click();
    await expect.poll(() => savedCount(rx, '아침')).toBe(0);
  });
});

test('체크 요청이 엇갈려도 먼저 저장한 사람의 취소 권한을 유지한다', async ({ browser }, info) => {
  test.skip(...waiting('dose'));
  await twoGuardians(browser, info, async (s, a, b) => {
    const [rx] = s.prescriptions;
    let release;
    const gate = new Promise((resolve) => { release = resolve; });
    await onSave(a, async (route) => {
      await gate;
      await route.continue();
    });
    try {
      await giveOnHome(a, '아침');
      await giveOnHome(b, '아침');
      await expect.poll(() => savedCount(rx, '아침')).toBe(rx.medication_ids.length);
      const received = a.waitForResponse((r) => r.request().method() === 'PUT' && r.url().endsWith('/doses'));
      release();
      expect((await received).status()).toBe(200);
      await cancelOnHome(b, '아침');
      await expect.poll(() => savedCount(rx, '아침')).toBe(0);
      await expect(doneTab(a, '아침')).toHaveCount(0, { timeout: 8_000 });
    } finally {
      release();
    }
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
    // 5초 조회는 바뀐 것이 있을 때만 체크 기록을 받아요(#264). 먼저 체크해서 받게 하고, 그 첫 조회를 붙잡아요.
    await giveOnHome(a, '아침');
    await expect.poll(() => held, { timeout: 8_000 }).toBeGreaterThan(0);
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
  expect(await savedCount(rx, '아침')).toBe(0);
});

test('공유를 해제하면 부보호자 화면에서 아이의 약이 사라진다', async ({ browser }, info) => {
  test.skip(...waiting('dose'));
  await twoGuardians(browser, info, async (s, _a, b) => {
    await expect(slotTab(b, '아침')).toBeVisible();
    expect((await api(`/caregivers/${s.helper.id}`, s.owner, { method: 'DELETE' })).ok).toBe(true);
    await expect(main(b)).not.toContainText('뮤코펙트시럽', { timeout: 8_000 });
    expect(await savedCount(s.prescriptions[0], '아침')).toBe(0);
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
