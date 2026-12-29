import { addDays, api, expect, main, openHome, seed, switchChild, test } from './helpers.mjs';
import { makeRequest } from './screens.mjs';

// 기록의 가이드, 건강, 어린이집 탭은 목록을 10개씩 나눠 보여요. 쪽 번호는 주소(?page=2)에 남아요.

const TOTAL = 12;
// 넓은 화면은 옆에 펼친 가이드도 article이라, 지우기 버튼이 있는 목록 카드만 세요.
const guideCards = (page) => main(page).getByRole('article').filter({ has: page.getByRole('button', { name: /처방 기록 지우기$/ }) });
const healthCards = (page) => main(page).getByRole('list', { name: '건강기록' }).locator(':scope > li');
const requestRows = (page) => main(page).getByRole('region', { name: '보낸 투약의뢰서' }).getByRole('listitem');
const pager = (page, label) => main(page).getByRole('navigation', { name: `${label} 쪽 번호` });
const top = async (locator) => (await locator.first().boundingBox()).y;

/** 처방과 가이드가 TOTAL개씩 있는 가온이. 처방은 건강기록에도 하나씩 남아요. */
async function seedMany() {
  const s = await seed(TOTAL);
  for (const { id } of s.prescriptions) expect((await api(`/prescriptions/${id}/guide`, s.owner, { method: 'POST' })).ok).toBe(true);
  return s;
}

for (const width of [390, 1440]) {
  test(`가이드와 건강 탭은 10개씩 보이고, 쪽을 바꾸면 목록의 처음부터 보인다: ${width}px`, async ({ page }) => {
    const s = await seedMany();
    await page.setViewportSize({ width, height: 844 });
    await openHome(page, s);
    for (const [tab, label, rows] of [['guides', '가이드', guideCards(page)], ['health', '건강기록', healthCards(page)]]) {
      await page.goto(`/history?tab=${tab}`);
      await expect(rows).toHaveCount(10);
      const nav = pager(page, label);
      await expect(nav.getByRole('button', { name: '이전 쪽' })).toHaveAttribute('aria-disabled', 'true');
      await nav.getByRole('button', { name: '다음 쪽' }).click();
      await expect(rows).toHaveCount(TOTAL - 10);
      await expect(nav.getByRole('button', { name: '2쪽' })).toHaveAttribute('aria-current', 'page');
      await expect(nav.getByRole('button', { name: '다음 쪽' })).toBeFocused();
      await expect(page).toHaveURL(new RegExp(`tab=${tab}&page=2$`));
      expect(await top(rows)).toBeGreaterThanOrEqual(56); // 상단 바(56px)에 가리지 않아요.
      await nav.getByRole('button', { name: '1쪽' }).click();
      await expect(rows).toHaveCount(10);
      expect(await top(rows)).toBeGreaterThanOrEqual(56);
    }
  });
}

test('가이드 탭: 가이드를 보고 돌아와도 보던 쪽이 열리고, 탭이나 아이를 바꾸면 첫 쪽부터 보인다', async ({ page }) => {
  const s = await seedMany();
  await page.setViewportSize({ width: 390, height: 844 });
  await openHome(page, s);
  await page.goto('/history?tab=guides&page=2');
  await expect(guideCards(page)).toHaveCount(TOTAL - 10);
  await expect(main(page).getByRole('heading', { level: 3 }).first()).toContainText(`${TOTAL}개`); // 그 달의 전체 개수
  await guideCards(page).first().getByRole('button', { name: /가이드 보기/ }).click();
  await expect(page).toHaveURL(/\/guide$/);
  await page.getByRole('button', { name: '나중에 할게요' }).click({ timeout: 2_000 }).catch(() => {});
  await page.getByRole('button', { name: '가이드 목록으로' }).click();
  await expect(page).toHaveURL(/tab=guides&page=2$/);
  await expect(guideCards(page)).toHaveCount(TOTAL - 10);

  await page.getByRole('radio', { name: '건강' }).click();
  await expect(healthCards(page)).toHaveCount(10);
  await pager(page, '건강기록').getByRole('button', { name: '2쪽' }).click();
  await switchChild(page, '나래');
  await expect(page).toHaveURL(/\/history\?tab=health$/);
});

test('가이드 탭: 넓은 화면에서 쪽을 바꾸면 옆에 그 쪽의 첫 가이드가 펼쳐진다', async ({ page }) => {
  const s = await seedMany();
  await page.setViewportSize({ width: 1440, height: 900 });
  await openHome(page, s);
  await page.goto('/history?tab=guides');
  await guideCards(page).nth(3).getByRole('button', { name: /가이드 보기/ }).click();
  await expect(guideCards(page).nth(3).getByText('보는 중')).toBeVisible();
  await pager(page, '가이드').getByRole('button', { name: '2쪽' }).click();
  await expect(guideCards(page).first().getByText('보는 중')).toBeVisible();
});

test('가이드 탭: 넓은 화면에서 옆에 펼친 약별 복용법은 한 장씩 보이고, 끌거나 탭을 눌러 넘긴다', async ({ page }) => {
  const s = await seed();
  expect((await api(`/prescriptions/${s.prescriptions[0].id}/guide`, s.owner, { method: 'POST' })).ok).toBe(true);
  await page.setViewportSize({ width: 1440, height: 900 });
  await openHome(page, s);
  await page.goto('/history?tab=guides');
  const howTo = main(page).getByRole('region', { name: '약별 복용법' });
  const tabs = howTo.getByRole('tab');
  const card = howTo.locator('[role=tabpanel]:not([inert])'); // 뒤에 겹친 카드는 inert예요.
  await expect(tabs.first()).toHaveAttribute('aria-selected', 'true');
  await expect(card).toHaveCount(1);

  await card.scrollIntoViewIfNeeded();
  const box = await card.boundingBox();
  await page.mouse.move(box.x + box.width / 2, box.y + 40);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 - 120, box.y + 40, { steps: 6 });
  await page.mouse.up();
  await expect(tabs.nth(1)).toHaveAttribute('aria-selected', 'true');
  await expect(card).toHaveCount(1);

  await page.waitForTimeout(600); // 넘어가는 동안(0.55초)에는 탭을 눌러도 바뀌지 않아요.
  await tabs.first().click();
  await expect(tabs.first()).toHaveAttribute('aria-selected', 'true');
});

test('어린이집 탭: 10개씩 보이고, 투약 결과를 보고 돌아와도 보던 쪽이 열린다', async ({ page }) => {
  const s = await seed();
  const [medication] = s.prescriptions[0].medication_ids;
  for (let i = 0; i < TOTAL; i += 1) await makeRequest(s, { medication_id: medication, slot: ['아침', '점심', '저녁'][i % 3], date: addDays(s.today, Math.floor(i / 3)) });
  await page.setViewportSize({ width: 390, height: 844 });
  await openHome(page, s);
  await page.goto('/history?tab=daycare');
  await expect(requestRows(page)).toHaveCount(10);
  await pager(page, '투약의뢰서').getByRole('button', { name: '2쪽' }).click();
  await expect(requestRows(page)).toHaveCount(TOTAL - 10);
  await requestRows(page).first().getByRole('button').click();
  await expect(page).toHaveURL(/\/medication-request\/result/);
  await page.getByRole('button', { name: '뒤로' }).click();
  await expect(page).toHaveURL(/tab=daycare&page=2$/);
  await expect(requestRows(page)).toHaveCount(TOTAL - 10);
});

for (const [size, width] of [['휴대폰', 390], ['넓은 화면', 1440]]) {
  test(`어린이집 탭: 열어 둔 의뢰서에 선생님의 결과가 새로고침 없이 나타난다 (${size})`, async ({ page }) => {
    const s = await seed();
    const request = await makeRequest(s);
    await page.setViewportSize({ width, height: 900 });
    await openHome(page, s);
    await page.goto('/history?tab=daycare');
    await requestRows(page).first().getByRole('button').click();
    await expect(main(page).getByText('선생님이 아직 투약확인서를 쓰지 않았어요.')).toBeVisible();
    const sent = await api('/shared/medication-requests/result', s.owner, {
      method: 'POST',
      body: JSON.stringify({
        token: request.share_token, teacher_name: '가상교사', teacher_signature: request.guardian_signature,
        items: request.items.map((i) => ({ item_id: i.item_id, result: 'GIVEN', given_time: '00:00', given_amount: '5mL' })),
      }),
    });
    expect(sent.status).toBe(200);
    await page.clock.runFor(6_000); // 5초마다 확인해요
    await expect(main(page).getByText(/투약자 가상교사/)).toBeVisible();
    await expect(main(page).getByRole('button', { name: '이 의뢰서 지우기' })).toHaveCount(0);
  });
}

test('어린이집 탭: 새로 열면 목록과 상세를 한 번씩만 받고, 버전을 받지 못해도 목록은 보인다', async ({ page }) => {
  const s = await seed();
  await makeRequest(s);
  await page.setViewportSize({ width: 1440, height: 900 });
  await openHome(page, s);
  const got = { list: 0, detail: 0 };
  page.on('request', (r) => {
    const { pathname } = new URL(r.url());
    if (r.method() !== 'GET') return;
    if (/\/children\/\d+\/medication-requests$/.test(pathname)) got.list += 1;
    if (/\/medication-requests\/\d+$/.test(pathname)) got.detail += 1;
  });
  const waiting = main(page).getByText('선생님이 아직 투약확인서를 쓰지 않았어요.');
  await page.goto('/history?tab=daycare');
  await expect(waiting).toBeVisible();
  const checked = page.waitForResponse('**/api/v1/children/versions');
  await page.clock.runFor(6_000); // 바뀐 것이 없으면 5초마다 확인해도 다시 받지 않아요
  await checked;
  await page.waitForLoadState('networkidle');
  expect(got).toEqual({ list: 1, detail: 1 });

  await page.route('**/api/v1/children/versions', (r) => r.fulfill({ status: 500, json: {} }));
  await page.reload();
  await page.clock.runFor(3_000);
  await expect(requestRows(page)).toHaveCount(1);
  await expect(waiting).toBeVisible();
});

test('어린이집 탭: 휴대폰에서 의뢰서를 지우면 목록으로 돌아가고 서버에서도 없어진다', async ({ page }) => {
  const s = await seed();
  const request = await makeRequest(s);
  await page.setViewportSize({ width: 390, height: 844 });
  await openHome(page, s);
  await page.goto('/history?tab=daycare');
  await requestRows(page).first().getByRole('button').click();
  await main(page).getByRole('button', { name: '이 의뢰서 지우기' }).click();
  const dialog = page.getByRole('alertdialog');
  await dialog.getByRole('button', { name: '취소' }).click();
  await expect(dialog).toHaveCount(0);
  expect((await api(`/medication-requests/${request.request_id}`, s.owner)).status).toBe(200);

  await main(page).getByRole('button', { name: '이 의뢰서 지우기' }).click();
  await dialog.getByRole('button', { name: '지우기', exact: true }).click();
  await expect(page).toHaveURL(/tab=daycare$/);
  await expect(main(page).getByText('아직 보낸 투약의뢰서가 없어요.')).toBeVisible();
  expect((await api(`/medication-requests/${request.request_id}`, s.owner)).status).toBe(404);
});

test('어린이집 탭: 넓은 화면에서 고른 의뢰서를 지우면 남은 첫 의뢰서가 펼쳐진다', async ({ page }) => {
  const s = await seed();
  const [medication] = s.prescriptions[0].medication_ids;
  for (const days of [0, 1]) await makeRequest(s, { medication_id: medication, slot: '점심', date: addDays(s.today, days) });
  await page.setViewportSize({ width: 1440, height: 900 });
  await openHome(page, s);
  await page.goto('/history?tab=daycare');
  await requestRows(page).nth(1).getByRole('button').click();
  await expect(requestRows(page).nth(1).getByRole('button')).toHaveAttribute('aria-current', 'true');
  await main(page).getByRole('button', { name: '이 의뢰서 지우기' }).click();
  await page.getByRole('alertdialog').getByRole('button', { name: '지우기', exact: true }).click();
  await expect(requestRows(page)).toHaveCount(1);
  await expect(requestRows(page).first().getByRole('button')).toHaveAttribute('aria-current', 'true');
  await expect(main(page).getByRole('button', { name: '이 의뢰서 지우기' })).toBeVisible();
});

test('어린이집 탭: 50개가 넘으면 이어 받고, 이어 받기에 실패하면 받은 것은 두고 다시 시도할 수 있다', async ({ page }) => {
  const s = await seed();
  await makeRequest(s);
  let fail = true;
  await page.route('**/api/v1/children/*/medication-requests*', async (r) => {
    const from = Number(new URL(r.request().url()).searchParams.get('offset') ?? 0);
    if (from && fail) return r.fulfill({ status: 500, json: {} });
    const [row] = await (await r.fetch({ url: r.request().url().replace(/offset=\d+/, 'offset=0') })).json();
    return r.fulfill({ json: Array.from({ length: from ? 3 : 50 }, (_, i) => ({ ...row, request_id: 900_000 + from + i })) });
  });
  await openHome(page, s);
  await page.goto('/history?tab=daycare&page=5');
  const failed = main(page).getByText('나머지 투약의뢰서를 받지 못했어요.');
  await expect(failed).toBeVisible();
  await expect(requestRows(page)).toHaveCount(10);
  fail = false;
  await main(page).getByRole('button', { name: '다시 시도' }).click();
  await pager(page, '투약의뢰서').getByRole('button', { name: '6쪽' }).click();
  await expect(requestRows(page)).toHaveCount(3);
  await expect(failed).toHaveCount(0);
});

test('기록이 10개 이하이면 쪽 번호가 보이지 않는다', async ({ page }) => {
  const s = await seed(2);
  await openHome(page, s);
  await page.goto('/history?tab=health');
  await expect(healthCards(page)).toHaveCount(2);
  await expect(main(page).getByRole('navigation')).toHaveCount(0);
});
