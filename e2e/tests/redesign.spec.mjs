import { api, doneTab, expect, giveOnHome, openHome, seed, slotTab, slots, test } from './helpers.mjs';

// 새 디자인: 올리브 머리와 홈, 본인 동의. 안전 안내가 새 화면에서도 그대로 보이는지도 함께 봐요.

const noSideScroll = async (page) =>
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false);

test('올리브 머리: MY 화면 높이와 첫 카드 위치', async ({ page }) => {
  const s = await seed();
  await openHome(page, s);
  for (const [width, min] of [[390, 241], [1440, 254]]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/my');
    const hero = page.locator('[data-app-hero]');
    await expect(hero.getByRole('heading', { name: 'MY', level: 1 })).toBeVisible();
    const box = await hero.boundingBox();
    expect(box.y + box.height).toBeGreaterThanOrEqual(min);
    const card = await page.locator('[data-hero-card]').boundingBox(); // MY의 첫 카드에 단다
    expect(Math.abs(box.y + box.height - card.y - 44)).toBeLessThanOrEqual(1);
    await noSideScroll(page);
  }
});

test('올리브 머리: 상단바의 창이 카드에 가리지 않고 글자가 보인다', async ({ page }) => {
  const s = await seed();
  await openHome(page, s);
  await page.getByRole('button', { name: /아이 바꾸기, 지금은/ }).click();
  const menu = page.getByRole('dialog', { name: '아이 선택과 메뉴' });
  await menu.getByRole('button', { name: /^나래/ }).click({ trial: true });
  await expect(menu.getByRole('button', { name: '아이 정보 관리' })).toHaveCSS('color', 'rgb(48, 41, 35)');
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: /^알림( [0-9]+개)?$/ }).click();
  await expect(page.getByRole('dialog', { name: '알림' }).getByRole('heading', { name: '알림' })).toHaveCSS('color', 'rgb(48, 41, 35)');
});

/** 아이 목록에서 가온이의 이름과 알레르기만 바꿔요. openHome보다 먼저 불러요. */
const withChild = (page, s, { name = '가온', allergies }) =>
  page.route('**/api/v1/children', async (route) => {
    if (route.request().method() !== 'GET') return route.continue();
    const response = await route.fetch();
    const rows = await response.json();
    return route.fulfill({
      response,
      json: rows.map((c) => (String(c.child_id) === String(s.children['가온']) ? { ...c, name, allergies: allergies.join(', ') } : c)),
    });
  });

const CASES = [
  ['서준', ['땅콩']],
  ['남궁서준아', ['땅콩', '계란', '우유']],
  ['알렉산드리아김', ['페니실린', '세팔로스포린', '이부프로펜']],
];
for (const width of [320, 360, 390, 1024, 1280]) {
  for (const [name, allergies] of CASES) {
    test(`홈 머리: ${width}px ${name} 탭이 머리 안에 있고 카드에 가리지 않는다`, async ({ page }) => {
      const s = await seed();
      await page.setViewportSize({ width, height: 900 });
      await withChild(page, s, { name, allergies });
      await openHome(page, s);
      const hero = page.locator('[data-app-hero]');
      await expect(hero.getByRole('heading', { name: new RegExp(`${name}의 하루`) })).toBeVisible();
      await expect(hero.getByText(allergies.at(-1)).filter({ visible: true }).first()).toBeVisible();
      const band = await hero.boundingBox();
      const tabs = await slots(page).getByRole('tablist').boundingBox();
      const picked = slots(page).getByRole('tab', { selected: true });
      const card = await page.locator(`[id="${await picked.getAttribute('aria-controls')}"]`).boundingBox();
      expect(tabs.y).toBeGreaterThanOrEqual(band.y);
      expect(tabs.y + tabs.height).toBeLessThanOrEqual(band.y + band.height);
      expect(tabs.y + tabs.height).toBeLessThanOrEqual(card.y);
      await noSideScroll(page);
    });
  }
}

test('홈: 병용금기 확인에 실패하면 문제없음처럼 보이지 않는다', async ({ page }) => {
  const s = await seed();
  await page.route('**/api/v1/children/*/medication-interactions*', (r) =>
    r.fulfill({ json: { interactions: [], unchecked: [], dur_checked: false, checked_count: 2 } }));
  await openHome(page, s);
  await expect(page.getByRole('button', { name: /함께 먹는 약 확인/ })).toContainText('병용금기를 확인하지 못했어요');
});

test('홈: 함께 먹는 약 확인을 받지 못하면 알리고 다시 확인할 수 있다', async ({ page }) => {
  const s = await seed();
  let fail = true;
  await page.route('**/api/v1/children/*/medication-interactions*', (r) =>
    fail ? r.fulfill({ status: 500, json: {} }) : r.fulfill({ json: { interactions: [], unchecked: [], dur_checked: true, checked_count: 2 } }));
  await openHome(page, s);
  const notice = page.getByRole('status').filter({ hasText: '함께 먹는 약을 확인하지 못했어요.' });
  await expect(notice).toBeVisible();
  fail = false;
  await notice.getByRole('button', { name: '다시 확인' }).click();
  await expect(notice).toHaveCount(0);
});

test('홈: 겹치는 약이 없던 아이도 약이 바뀐 뒤 확인을 받지 못하면 알린다', async ({ page }) => {
  const s = await seed(2);
  let fail = false;
  await page.route('**/api/v1/children/*/medication-interactions*', (r) =>
    fail ? r.fulfill({ status: 500, json: {} }) : r.fulfill({ json: { interactions: [], unchecked: [], dur_checked: true, checked_count: 2 } }));
  await openHome(page, s);
  await expect(page.getByText(/함께 먹는 약/)).toHaveCount(0);
  fail = true;
  // 다른 기기에서 약이 바뀌면 홈이 다시 확인해요.
  expect((await api(`/prescriptions/${s.prescriptions[1].id}`, s.owner, { method: 'DELETE' })).status).toBe(204);
  await expect(page.getByText('함께 먹는 약을 확인하지 못했어요.')).toBeVisible({ timeout: 15_000 });
});

test('홈: 다시 확인하는 동안에도 실패 안내가 남아 있다', async ({ page }) => {
  const s = await seed();
  await withChild(page, s, { allergies: ['땅콩'] });
  let release;
  let hold = null;
  await page.route(/\/api\/v1\/children\/\d+\/(medication-interactions|allergy-warnings)/, async (r) => {
    await hold;
    await r.fulfill({ status: 500, json: {} });
  });
  await openHome(page, s);
  hold = new Promise((resolve) => { release = resolve; });
  for (const text of ['지금 쓰는 약의 알레르기를 확인하지 못했어요.', '함께 먹는 약을 확인하지 못했어요.']) {
    const row = page.getByRole('status').filter({ hasText: text, visible: true });
    await row.getByRole('button', { name: '다시 확인' }).click();
    await expect(row.getByRole('button', { name: '다시 확인하는 중…' })).toBeFocused();
  }
  release();
  await expect(page.getByRole('button', { name: '다시 확인', exact: true }).filter({ visible: true })).toHaveCount(2);
});

test('홈: 알레르기 확인에 실패하면 다시 확인할 수 있다', async ({ page }) => {
  const s = await seed();
  await withChild(page, s, { allergies: ['땅콩'] });
  await page.route('**/api/v1/children/*/allergy-warnings*', (r) => r.fulfill({ status: 500, json: {} }));
  await openHome(page, s);
  await expect(page.getByText('지금 쓰는 약의 알레르기를 확인하지 못했어요.').filter({ visible: true })).toBeVisible();
  await expect(page.getByRole('button', { name: '다시 확인' }).filter({ visible: true })).toBeVisible();
});

const HIT = { level: 'warning', source: 'home', home_medication_id: 999991, name: '걸린약', reason: '땅콩 성분이 들어 있어요.' };
const UNCHECKED = { level: 'unchecked', source: 'home', home_medication_id: 999992, name: '모르는약', reason: '' };
const allergyModal = (page) => page.getByRole('alertdialog', { name: '알레르기를 확인해야 하는 약이 있어요' });
const top = async (l) => (await l.filter({ visible: true }).first().boundingBox()).y;
/** 땅콩 알레르기가 있는 가온이의 홈. warnings는 그때그때 바꿀 수 있어요. */
async function openAllergyHome(page, reply, width = 390) {
  const s = await seed();
  await page.setViewportSize({ width, height: 844 });
  await withChild(page, s, { allergies: ['땅콩'] });
  await page.route('**/api/v1/children/*/allergy-warnings*', (r) => r.fulfill(reply()));
  await openHome(page, s);
  return s;
}

for (const [what, reply, notice] of [
  ['확인 실패', { status: 500, json: {} }, '지금 쓰는 약의 알레르기를 확인하지 못했어요.'],
  ['확인하지 못한 약', { json: { warnings: [UNCHECKED], unchecked_allergies: [] } }, '알레르기를 확인하지 못한 약이 있어요: 모르는약.'],
]) {
  test(`홈: 휴대폰에서 배지로 알 수 없는 알레르기 안내는 먹였어요 버튼보다 위에 있다: ${what}`, async ({ page }) => {
    await openAllergyHome(page, () => reply);
    await expect(page.getByText(notice).filter({ visible: true })).toHaveCount(1);
    expect(await top(page.getByText(notice))).toBeLessThan(await top(slots(page).getByRole('button', { name: /먹였어요$/ })));
    await expect(allergyModal(page)).toHaveCount(0);
  });
}

for (const width of [390, 1440]) {
  test(`홈: 알레르기에 걸린 약은 창으로 먼저 알리고 X를 눌러야 닫힌다: ${width}px`, async ({ page }) => {
    let warnings = [HIT];
    await openAllergyHome(page, () => ({ json: { warnings, unchecked_allergies: [] } }), width);
    const modal = allergyModal(page);
    for (const text of ['걸린약', '땅콩 성분이 들어 있어요.', '먹이거나 바르기 전에 처방한 의사나 약사에게 꼭 확인해 주세요.']) await expect(modal).toContainText(text);
    // 키보드로도 창 밖에 나가지 않아요.
    await page.keyboard.press('Shift+Tab');
    expect(await modal.evaluate((el) => el.contains(document.activeElement))).toBe(true);
    await page.keyboard.press('Tab');
    await expect(modal.getByRole('button', { name: '닫기' })).toBeFocused();
    // Esc나 바깥을 눌러도 닫히지 않고, 뒤의 먹였어요도 눌리지 않아요.
    await page.keyboard.press('Escape');
    await page.mouse.click(5, 5);
    await expect(modal.getByRole('button')).toHaveCount(1);
    await expect(slots(page).locator('[role=tabpanel]:not([inert])').getByRole('button', { name: /먹였어요$/ }).last().click({ trial: true, timeout: 1000 })).rejects.toThrow();
    await modal.getByRole('button', { name: '닫기' }).click();
    await expect(modal).toHaveCount(0);
    // 닫은 뒤에도 이유는 홈의 빨간 카드에서 다시 볼 수 있어요. 휴대폰은 약 카드 아래예요.
    const card = page.getByRole('heading', { name: '알레르기를 확인해야 하는 약이 있어요' });
    await expect(card).toBeVisible();
    if (width === 390) expect(await top(card)).toBeGreaterThan(await top(slots(page).getByRole('button', { name: /먹였어요$/ })));
    // 다른 화면에 다녀와도 다시 막지 않고, 앱을 새로 열면 다시 알려요.
    await page.getByRole('link', { name: 'MY' }).or(page.getByRole('button', { name: 'MY' })).filter({ visible: true }).first().click();
    await expect(page.getByRole('heading', { name: 'MY', level: 1 })).toBeVisible();
    await page.getByRole('link', { name: '홈' }).or(page.getByRole('button', { name: '홈' })).filter({ visible: true }).first().click();
    await expect(card).toBeVisible();
    await expect(modal).toHaveCount(0);
    warnings = [HIT, { ...HIT, home_medication_id: 999993, name: '새로걸린약' }];
    await page.reload();
    await expect(modal).toContainText('새로걸린약');
  });
}

/** 아침 탭을 기다리지 않고 홈을 열어요. 받지 못했거나 받는 중인 화면을 볼 때 써요. */
async function visitHome(page, s) {
  await page.clock.install({ time: new Date(`${s.today}T09:00:00+09:00`) });
  await page.addInitScript((token) => sessionStorage.setItem('access_token', token), s.owner.token);
  await page.goto('/home');
}

test('홈: 아이 목록을 받지 못하면 아이가 없다고 하지 않고 다시 불러올 수 있다', async ({ page }) => {
  const s = await seed();
  let fail = true;
  await page.route('**/api/v1/children', (r) => (fail ? r.fulfill({ status: 500, json: {} }) : r.continue()));
  await visitHome(page, s);
  await expect(page.getByText('아이 정보를 불러오지 못했어요')).toBeVisible();
  await expect(page.getByText('먼저 아이를 등록해 주세요')).toHaveCount(0);
  fail = false;
  await page.getByRole('button', { name: '다시 불러오기' }).click();
  await expect(page.getByRole('heading', { name: /가온의 하루/ })).toBeVisible();
});

test('홈: 기록을 받는 동안 약이 없다고 하지 않는다', async ({ page }) => {
  const s = await seed();
  let release;
  const held = new Promise((resolve) => { release = resolve; });
  await page.route('**/api/v1/children/*/prescriptions*', async (r) => { await held; await r.continue(); });
  await visitHome(page, s);
  await expect(page.getByText('오늘 먹을 약을 불러오고 있어요.')).toBeVisible();
  await expect(page.getByText(/첫 처방을 등록해 볼까요|지금 먹고 있는 약이 없어요/)).toHaveCount(0);
  release();
  await expect(slots(page).getByRole('tab', { name: /^아침,/ })).toBeVisible();
});

test('홈: 필요할 때 쓰는 약만 있어도 기록 칸과 집 약이 보인다', async ({ page }) => {
  const s = await seed();
  await page.route(/\/api\/v1\/prescriptions\/\d+$/, async (route) => {
    const response = await route.fetch();
    const detail = await response.json();
    return route.fulfill({
      response,
      json: { ...detail, medications: detail.medications.map((m) => ({ ...m, as_needed: true, daily_count: null, max_daily_count: 3, usage: '필요시', slots: [] })) },
    });
  });
  await visitHome(page, s);
  await expect(page.getByRole('region', { name: '필요할 때 쓰는 약' })).toContainText('뮤코펙트시럽');
  await expect(page.getByRole('region', { name: /집에서 함께 쓰는 약/ })).toBeVisible();
  await expect(slots(page)).toHaveCount(0);
});

test('홈: 카드를 옆으로 밀면 다음 먹는 때로 넘어가고, 밀다가 먹였어요가 눌리지 않는다', async ({ page }) => {
  const s = await seed();
  await page.setViewportSize({ width: 390, height: 900 });
  await openHome(page, s);
  const saves = [];
  page.on('request', (r) => { if (/\/doses$/.test(r.url()) && r.method() !== 'GET') saves.push(r.url()); });
  const front = slots(page).getByRole('tab', { selected: true });
  await expect(front).toHaveAccessibleName(/^점심/);
  const button = await slots(page).getByRole('tabpanel').filter({ hasText: '점심 약' }).getByRole('button', { name: /먹였어요$/ }).last().boundingBox();
  const y = button.y + button.height / 2;
  await page.mouse.move(button.x + button.width - 20, y);
  await page.mouse.down();
  await page.mouse.move(button.x + 60, y, { steps: 6 });
  await page.mouse.up();
  await expect(front).toHaveAccessibleName(/^저녁/);
  expect(saves).toEqual([]);
});

test.describe('터치', () => {
  test.use({ hasTouch: true });
  for (const width of [320, 390]) {
    test(`홈: 옆 카드를 터치하면 넘어가기만 하고 먹였어요가 저장되지 않는다: ${width}px`, async ({ page }) => {
      const s = await seed();
      await page.setViewportSize({ width, height: 900 });
      await openHome(page, s);
      const saves = [];
      page.on('request', (r) => { if (/\/doses$/.test(r.url()) && r.method() !== 'GET') saves.push(r.url()); });
      const front = slots(page).getByRole('tab', { selected: true });
      for (const [x, name] of [[width - 8, /^저녁/], [8, /^점심/], [8, /^아침/]]) {
        // 옆 카드는 앞으로 나오면서 이 높이에 '먹였어요'가 와요.
        const button = await slots(page).locator('[role=tabpanel]:not([inert])').getByRole('button', { name: /먹였어요$/ }).last().boundingBox();
        await page.touchscreen.tap(x, button.y + button.height / 2);
        await expect(front).toHaveAccessibleName(name);
        await page.waitForTimeout(700); // 뒤늦은 click과 카드가 멈출 때까지 기다려요
      }
      expect(saves).toEqual([]);
      const save = page.waitForRequest((r) => /\/doses$/.test(r.url()) && r.method() !== 'GET', { timeout: 5000 });
      await slots(page).locator('[role=tabpanel]:not([inert])').getByRole('button', { name: /먹였어요$/ }).last().tap();
      await save;
    });
  }

  test('홈: 빠르게 두 번 터치해도 새로 나온 카드의 약은 저장되지 않는다', async ({ page }) => {
    const s = await seed();
    await page.setViewportSize({ width: 390, height: 900 });
    await openHome(page, s);
    const saves = [];
    page.on('request', (r) => { if (/\/doses$/.test(r.url()) && r.method() !== 'GET') saves.push(r.url()); });
    const front = slots(page).getByRole('tab', { selected: true });
    const button = await slots(page).locator('[role=tabpanel]:not([inert])').getByRole('button', { name: /먹였어요$/ }).last().boundingBox();
    const y = button.y + button.height / 2;
    const twice = async (x, x2) => {
      await page.touchscreen.tap(x, y);
      await page.waitForTimeout(120);
      await page.touchscreen.tap(x2, y);
      await page.waitForTimeout(900);
    };
    // 옆 카드 끝을 두 번: 넘어가기만 해요.
    await twice(button.x + button.width + 30, button.x + button.width - 10);
    await expect(front).toHaveAccessibleName(/^저녁/);
    expect(saves).toEqual([]);
    await slotTab(page, '점심').click();
    // '먹였어요'를 두 번: 점심만 저장하고 저녁은 그대로예요.
    await twice(195, 195);
    await expect(front).toHaveAccessibleName(/^저녁/);
    await expect(front).not.toHaveAccessibleName(/먹였어요/);
    expect(saves).toHaveLength(1);
  });

  test('홈: 먹였어요를 누른 직후 탭으로 고른 약은 바로 저장된다', async ({ page }) => {
    const s = await seed();
    await page.setViewportSize({ width: 390, height: 900 });
    await openHome(page, s);
    for (const slot of ['아침', '점심', '저녁']) await giveOnHome(page, slot);
    for (const slot of ['아침', '점심', '저녁']) await expect(doneTab(page, slot)).toBeVisible();
  });
});

/** 먹는 때를 이것만 남긴 약으로 바꿔요. */
const onlySlots = (page, names) => page.route(/\/api\/v1\/prescriptions\/\d+$/, async (route) => {
  const response = await route.fetch();
  const detail = await response.json();
  return route.fulfill({ response, json: { ...detail, medications: detail.medications.map((m) => ({ ...m, daily_count: names.length, slots: names })) } });
});

/** 앞 카드의 제목 줄을 옆으로 끌어요. */
async function dragCard(page, dx) {
  const card = await slots(page).locator('[role=tabpanel]:not([inert])').boundingBox();
  const x = card.x + card.width / 2;
  await page.mouse.move(x, card.y + 24);
  await page.mouse.down();
  await page.mouse.move(x + dx, card.y + 24, { steps: 6 });
  await page.mouse.up();
}

test('홈: 먹는 때가 둘이면 카드가 없는 쪽으로는 넘어가지 않는다', async ({ page }) => {
  const s = await seed();
  await onlySlots(page, ['아침', '저녁']);
  await openHome(page, s); // 09:00이라 아침이 앞이고 저녁은 오른쪽이에요
  await slotTab(page, '아침').click();
  await dragCard(page, 150);
  await expect(slotTab(page, '아침')).toHaveAttribute('aria-selected', 'true');
  await expect(slots(page).getByRole('button', { name: '이전 먹는 때' })).toBeDisabled();
  await dragCard(page, -150);
  await expect(slotTab(page, '저녁')).toHaveAttribute('aria-selected', 'true');
  await slots(page).getByRole('button', { name: '이전 먹는 때' }).click();
  await expect(slotTab(page, '아침')).toHaveAttribute('aria-selected', 'true');
});

test('홈: 카드를 끌다 놓은 뒤 키보드로 먹였어요를 누르면 한 번에 저장된다', async ({ page }) => {
  const s = await seed();
  await openHome(page, s);
  await slotTab(page, '아침').click();
  // 터치로 밀면 click이 따라오지 않아요. 끌기가 끊긴 경우로 같은 상태를 만들어요.
  await page.evaluate(() => {
    const card = document.querySelector('[role=tabpanel]:not([inert])');
    const at = card.getBoundingClientRect();
    const fire = (type, x) => card.dispatchEvent(new PointerEvent(type, { bubbles: true, pointerId: 1, isPrimary: true, button: 0, clientX: x, clientY: at.y + 20 }));
    const stack = card.closest('.hs-drag');
    stack.setPointerCapture = () => {};
    fire('pointerdown', at.x + 100); fire('pointermove', at.x + 120); fire('pointercancel', at.x + 120);
  });
  const save = page.waitForRequest((r) => /\/doses$/.test(r.url()) && r.method() !== 'GET', { timeout: 5000 });
  await slots(page).getByRole('tabpanel').getByRole('button', { name: /먹였어요$/ }).last().press('Enter');
  await save;
});

async function openConsent(page) {
  const sent = [];
  await page.route('**/api/v1/child-consents/preview', (r) =>
    r.fulfill({ json: { child_name: '민서', guardian_name: '김보호', expires_at: '2099-01-01T00:00:00+09:00' } }));
  await page.route('**/api/v1/child-consents/accept', (r) => { sent.push(r.request().postDataJSON()); return r.fulfill({ json: {} }); });
  await page.goto('/child-consent#test-token');
  await expect(page.getByRole('heading', { name: /민서 님/ })).toBeVisible();
  return sent;
}
const CONSENTS = [/내 개인정보/, /내 건강정보/];
const consent = (page, name) => page.getByRole('region', { name });

test('본인 동의: 접힌 상태에서도 중요한 내용이 보인다', async ({ page }) => {
  await openConsent(page);
  const refusal = '동의하지 않아도 돼요. 동의하지 않으면 보호자가 새 처방, 건강기록, 집 약을 새로 남길 수 없어요.';
  const lines = {
    [CONSENTS[0]]: ['이름 또는 별명, 생년월일, 체중, 성별', '호주 시드니에 있는 AWS 서버에 저장해요', '5일까지 남았다가', refusal],
    [CONSENTS[1]]: ['알레르기, 특이사항, 처방전', '호주 시드니에 있는 AWS 서버에', '미국 회사 Anthropic(Claude)', '챗봇 대화는 30일 뒤', refusal],
  };
  for (const name of CONSENTS) {
    await expect(consent(page, name).getByRole('button', { name: '자세히 보기' })).toHaveAttribute('aria-expanded', 'false');
    // 접힌 줄은 inert라 이 목록에 들어오지 않아요.
    const important = consent(page, name).getByRole('list', { name: /중요 내용$/ });
    for (const text of lines[name]) await expect(important).toContainText(text);
  }
});

test('본인 동의: 나머지 설명은 접혀 있고 자세히 보기로 펼친다', async ({ page }) => {
  await openConsent(page);
  for (const name of CONSENTS) {
    const more = consent(page, name).getByRole('button', { name: '자세히 보기' });
    await expect(more).toHaveAttribute('aria-expanded', 'false');
    const detail = page.locator(`[id="${await more.getAttribute('aria-controls')}"]`);
    await expect(detail).toHaveAttribute('inert', '');
    await more.click();
    await expect(more).toHaveAttribute('aria-expanded', 'true');
    await expect(detail).not.toHaveAttribute('inert', '');
    await expect(detail).toContainText('쓰는 곳:');
  }
});

test('본인 동의: 설명을 펼치지 않아도 두 항목에 체크하면 동의할 수 있다', async ({ page }) => {
  const sent = await openConsent(page);
  const submit = page.getByRole('button', { name: '동의하기' });
  for (const name of CONSENTS) {
    await expect(submit).toBeDisabled();
    await consent(page, name).getByText('위 내용을 읽었고 동의해요').click();
    await expect(consent(page, name).getByRole('checkbox')).toBeChecked();
  }
  await submit.click();
  await expect(page.getByText('동의를 마쳤어요')).toBeVisible();
  expect(sent).toEqual([{ token: 'test-token', version: 'draft-2026-12n', personal: true, health: true }]);
});

for (const width of [390, 1440]) {
  test(`처방 올리기: 머리에 있는 문서 종류와 아이 바꾸기가 눌린다: ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    const s = await seed();
    await openHome(page, s);
    await page.goto('/upload');
    const bag = page.getByRole('radio', { name: '약봉투' });
    await bag.click({ timeout: 5000 });
    await expect(bag).toHaveAttribute('aria-checked', 'true');
    await expect(page.getByRole('heading', { name: '약봉투 사진, PDF' })).toBeVisible();
    await page.getByRole('button', { name: '아이 바꾸기', exact: true }).click({ timeout: 5000 });
    await expect(page.getByRole('dialog', { name: '누구의 약을 볼까요?' })).toBeVisible();
  });
}

for (const width of [390, 1440]) {
  test(`홈, MY, 처방 올리기: 보이는 버튼이 다른 영역에 덮이지 않는다: ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    const s = await seed();
    await openHome(page, s);
    for (const path of ['/home', '/my', '/upload']) {
      await page.goto(path);
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
      await expect(page.locator('main button').first()).toBeVisible();
      // 버튼을 화면 가운데로 옮긴 뒤, 그 자리를 눌렀을 때 그 버튼이 눌리는지 봐요.
      const covered = await page.evaluate(() => [...document.querySelectorAll('button, a[href]')]
        .filter((el) => !el.closest('[inert], [aria-hidden="true"]') && el.getBoundingClientRect().width > 4)
        .filter((el) => {
          el.scrollIntoView({ block: 'center' });
          const r = el.getBoundingClientRect();
          return !el.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2));
        })
        .map((el) => (el.getAttribute('aria-label') ?? el.textContent).trim()));
      expect(covered, path).toEqual([]);
    }
  });
}
