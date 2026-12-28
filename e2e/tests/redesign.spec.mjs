import { api, doneTab, expect, giveOnHome, main, openFromBell, openHome, openLoginForm, savedGiven, seed, slotTab, slots, switchChild, test } from './helpers.mjs';
import { SCREENS, makeRequest, openHelper, openTeacher } from './screens.mjs';

// 새 디자인: 올리브 머리와 홈, 본인 동의, 기록, Pilly Chat, MY. 안전 안내가 새 화면에서도 그대로 보이는지도 함께 봐요.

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

test('홈: 휴대폰에서 알레르기 확인 실패 안내는 먹였어요 버튼보다 위에 있다', async ({ page }) => {
  const notice = page.getByText('지금 쓰는 약의 알레르기를 확인하지 못했어요.');
  await openAllergyHome(page, () => ({ status: 500, json: {} }));
  await expect(notice.filter({ visible: true })).toHaveCount(1);
  expect(await top(notice)).toBeLessThan(await top(slots(page).getByRole('button', { name: /먹였어요$/ })));
  await expect(page.getByRole('alertdialog')).toHaveCount(0);
});

const UNCHECKED_TITLE = '약사에게 알레르기를 꼭 알려 주세요';
for (const width of [390, 1440]) {
  test(`홈: 앱이 확인하지 못한 알레르기와 약은 창으로 먼저 알리고 X를 눌러야 닫힌다: ${width}px`, async ({ page }) => {
    let json = { warnings: [UNCHECKED], unchecked_allergies: ['복숭아'] };
    await openAllergyHome(page, () => ({ json }), width);
    const modal = page.getByRole('alertdialog', { name: UNCHECKED_TITLE });
    for (const text of ['문제가 없다는 뜻이 아니에요.', '복숭아', '모르는약']) await expect(modal).toContainText(text);
    await page.keyboard.press('Escape');
    await page.mouse.click(5, 5);
    await expect(modal.getByRole('button')).toHaveCount(1);
    await modal.getByRole('button', { name: '닫기' }).click();
    await expect(modal).toHaveCount(0);
    // 닫은 뒤에는 홈의 카드에서 다시 볼 수 있어요. 휴대폰은 약 카드 아래예요.
    const card = main(page).getByRole('region', { name: UNCHECKED_TITLE });
    for (const text of ['복숭아', '모르는약']) await expect(card).toContainText(text);
    if (width === 390) expect(await top(card)).toBeGreaterThan(await top(slots(page).getByRole('button', { name: /먹였어요$/ })));
    // 걸린 약도 있으면 두 번 막지 않고 한 창에서 같이 알려요.
    json = { warnings: [HIT, UNCHECKED], unchecked_allergies: ['복숭아'] };
    await page.reload();
    for (const text of ['걸린약', '땅콩 성분이 들어 있어요.', UNCHECKED_TITLE, '복숭아', '모르는약']) await expect(allergyModal(page)).toContainText(text);
    await allergyModal(page).getByRole('button', { name: '닫기' }).click();
    await expect(page.getByRole('alertdialog')).toHaveCount(0);
  });
}

test('홈: 닫은 알레르기 창은 내용이 줄어도 다시 막지 않고, 새 약이 생기면 다시 알린다', async ({ page }) => {
  let json = { warnings: [UNCHECKED], unchecked_allergies: ['복숭아'] };
  const s = await openAllergyHome(page, () => ({ json }));
  const modal = page.getByRole('alertdialog', { name: UNCHECKED_TITLE });
  const card = main(page).getByRole('region', { name: UNCHECKED_TITLE });
  // 다른 기기에서 집 약이 바뀌면 홈이 다시 확인해요.
  const change = async (next, name) => {
    json = next;
    const body = JSON.stringify({ name, started_on: s.today });
    expect((await api(`/children/${s.children['가온']}/home-medications`, s.owner, { method: 'POST', body })).ok).toBe(true);
  };
  await modal.getByRole('button', { name: '닫기' }).click();
  await change({ warnings: [], unchecked_allergies: ['복숭아'] }, '가상약하나');
  await expect(card).not.toContainText('모르는약', { timeout: 15_000 });
  await expect(modal).toHaveCount(0);
  await change({ warnings: [{ ...UNCHECKED, home_medication_id: 999994, name: '새로모르는약' }], unchecked_allergies: ['복숭아'] }, '가상약둘');
  await expect(modal).toContainText('새로모르는약', { timeout: 15_000 });
});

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
  await page.addInitScript((token) => localStorage.setItem('access_token', token), s.owner.token);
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
  test(`처방 올리기: 동의가 남았으면 찍기 전 확인 바로 위에서 알린다: ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    const s = await seed();
    await page.route('**/api/v1/children', async (route) => {
      if (route.request().method() !== 'GET') return route.continue();
      const response = await route.fetch();
      const json = await response.json();
      for (const child of json) child.consent = { ...child.consent, guardian_confirmed: false, can_register_prescription: false };
      return route.fulfill({ response, json });
    });
    await openHome(page, s);
    await page.goto('/upload');
    const consentCard = page.getByRole('alert').filter({ hasText: '동의를 마쳐야 처방을 올릴 수 있어요' });
    await expect(consentCard).toHaveCount(1);
    const top = await consentCard.boundingBox();
    const check = await page.getByRole('heading', { name: '찍기 전에 두 가지를 해 주세요' }).boundingBox();
    expect(check.y).toBeGreaterThanOrEqual(top.y + top.height);
    expect(check.y - top.y - top.height).toBeLessThan(48); // 사이에 다른 카드가 없어요.
    expect(check.x).toBeLessThan(top.x + top.width); // 같은 칸에 있어요.
    expect(check.x).toBeGreaterThanOrEqual(top.x);
    await page.getByRole('button', { name: '동의하러 가기' }).click({ timeout: 5000 });
    await expect(page).not.toHaveURL(/\/upload$/);
  });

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
  test(`새 디자인 화면: 보이는 버튼이 다른 영역에 덮이지 않는다: ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    const s = await seedGuide();
    await openHome(page, s);
    for (const path of ['/home', '/my', '/my/alarms', '/my/privacy', '/upload', '/chat', '/history', '/history?tab=guides', '/history?tab=health', '/history?tab=daycare']) {
      await page.goto(path);
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
      await expect(page.locator('main button').first()).toBeVisible();
      // 늦게 그려지는 줄과 버튼까지 본 뒤에 세요.
      await page.waitForLoadState('networkidle');
      await expect(main(page)).not.toContainText(/불러오고 있어요|확인하고 있어요/);
      // 버튼을 화면 가운데로 옮긴 뒤, 그 자리를 눌렀을 때 그 버튼이 눌리는지 봐요.
      const covered = await page.evaluate(() => [...document.querySelectorAll('button, a[href]')]
        // 접힌 '출처 보기' 안의 링크처럼 지금 보이지 않는 것은 빼요.
        .filter((el) => !el.closest('[inert], [aria-hidden="true"]') && el.checkVisibility() && el.getBoundingClientRect().width > 4)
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

/** 가온이의 처방에 가이드까지 만들어 둬요. Pilly Chat은 가이드가 있어야 물어볼 수 있어요. */
async function seedGuide() {
  const s = await seed();
  expect((await api(`/prescriptions/${s.prescriptions[0].id}/guide`, s.owner, { method: 'POST' })).ok).toBe(true);
  return s;
}

/** 본문이 머리에 걸친 자리에서, 바탕 없이 올리브 위에 그대로 놓인 어두운 글자를 찾아요. */
const darkOnOlive = (page) => page.evaluate(() => {
  const band = document.querySelector('[data-app-hero]').getBoundingClientRect();
  const isDark = (color) => color.match(/[\d.]+/g).slice(0, 3).reduce((sum, v) => sum + Number(v), 0) < 450;
  const found = [];
  const texts = document.createTreeWalker(document.querySelector('main'), NodeFilter.SHOW_TEXT);
  while (texts.nextNode()) {
    const parent = texts.currentNode.parentElement;
    if (!texts.currentNode.data.trim() || parent.getBoundingClientRect().width <= 1) continue;
    const range = document.createRange();
    range.selectNodeContents(texts.currentNode);
    const at = range.getBoundingClientRect();
    if (!at.width || at.top >= band.bottom) continue;
    let el = parent;
    while (el.tagName !== 'MAIN' && /, 0\)$/.test(getComputedStyle(el).backgroundColor)) el = el.parentElement;
    if (el.tagName === 'MAIN' && isDark(getComputedStyle(parent).color)) found.push(texts.currentNode.data.trim());
  }
  return found;
});

/** 본문의 첫 내용이 머리 아래쪽 44px에 걸치는지 봐요. */
async function expectOverlap(page) {
  const band = await page.locator('[data-app-hero]').boundingBox();
  const first = await main(page).locator(':scope > div > *').first().boundingBox();
  expect(Math.abs(band.y + band.height - first.y - 44)).toBeLessThanOrEqual(1);
}

for (const width of [320, 390, 1024, 1440]) {
  test(`기록: 머리의 네 탭이 눌리고 첫 내용이 머리에 걸쳐도 글자가 보인다: ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    const s = await seedGuide();
    await openHome(page, s);
    await page.goto('/history');
    const hero = page.locator('[data-app-hero]');
    await expect(hero.getByRole('heading', { name: '가온의 기록', level: 1 })).toBeVisible();
    for (const [label, content] of [['가이드', /가상의원/], ['건강', /병원, 날짜, 병명/], ['어린이집', /투약의뢰서 만들기/], ['복약', /집에서 쓰는 약|이번 달/]]) {
      const tab = hero.getByRole('radio', { name: label });
      await tab.click({ timeout: 5000 });
      await expect(tab).toHaveAttribute('aria-checked', 'true');
      await expect(main(page)).toContainText(content);
      await expect(main(page)).not.toContainText('불러오고 있어요');
      expect((await hero.boundingBox()).height).toBeGreaterThanOrEqual(width >= 1024 ? 198 : 185);
      await expectOverlap(page);
      expect(await darkOnOlive(page), label).toEqual([]);
      await noSideScroll(page);
    }
  });

  test(`기록: 처방이 없는 아이도 머리에 걸친 안내 글자가 보인다: ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    const s = await seed();
    for (const p of [...s.prescriptions, s.narae_prescription]) {
      expect((await api(`/prescriptions/${p.id}`, s.owner, { method: 'DELETE' })).status).toBe(204);
    }
    await visitHome(page, s);
    for (const [tab, content] of [['guides', '저장된 가이드가 없어요'], ['health', '아직 남긴 건강기록이 없어요.'], ['daycare', '정해진 때에 먹일 약이 남아 있을 때 만들 수 있어요.']]) {
      await page.goto(`/history?tab=${tab}`);
      await expect(main(page)).toContainText(content);
      expect(await darkOnOlive(page), tab).toEqual([]);
    }
  });
}

test('기록: 좁은 화면에서는 고른 날의 창이 Escape로 닫힌다', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openHome(page, await seed());
  await page.goto('/history');
  const today = page.getByRole('button', { name: /, 오늘, / });
  await today.click();
  const record = page.getByRole('dialog', { name: /오늘$/ });
  await expect(record).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(record).toHaveCount(0);
  await expect(today).toBeFocused();
});

const REPLY = '식후에 먹여 주세요.\n(출처: 식품의약품안전처 「가상 문서」)';
/** 답변은 정해 둔 글로 돌려주고, 보낸 질문을 모아요. saved: 서버에 저장된 지난 대화 */
async function fakeChat(page, saved = []) {
  const asked = [];
  await page.route('**/api/v1/prescriptions/*/chat', async (r) => {
    if (r.request().method() === 'GET') return r.fulfill({ json: { messages: saved } });
    asked.push(r.request().postDataJSON().message);
    await new Promise((resolve) => { setTimeout(resolve, 300); });
    return r.fulfill({ json: { reply: REPLY, category: 'dosage', needs_professional: true, sources: [{ title: '가상 문서', url: 'https://example.com/doc' }] } });
  });
  return asked;
}

for (const width of [320, 1280]) {
  test(`Pilly Chat: 답변에 이름표가 있고 추천 질문이 화면을 넘지 않는다: ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    const s = await seedGuide();
    const asked = await fakeChat(page);
    await openHome(page, s);
    await page.goto('/chat');
    // 묻기 전 첫 화면: 어떤 처방인지와 질문이 어디로 가는지 먼저 보여요.
    await expect(page.getByRole('heading', { name: /가온의 감기 처방,\s*궁금한 걸 물어보세요/ })).toBeVisible();
    await expect(page.getByText('질문과 처방 정보는 미국 Anthropic에 보내요. 이름이나 연락처는 적지 말아 주세요.')).toBeInViewport();
    await expect(page.getByText(/참고용이고, 진단이나 처방을 대신하지 않아요/)).toBeInViewport();
    await expect(page.getByText('대화는 30일 동안 저장되고 나만 볼 수 있어요.')).toBeInViewport();
    const suggestions = page.getByRole('group', { name: '추천 질문' }).getByRole('button');
    const fits = async () => {
      expect(await suggestions.count()).toBeGreaterThanOrEqual(1);
      for (const button of await suggestions.all()) {
        const box = await button.boundingBox();
        expect(box.x).toBeGreaterThanOrEqual(0);
        expect(box.x + box.width).toBeLessThanOrEqual(width);
      }
      await noSideScroll(page);
    };
    await fits();
    await suggestions.filter({ hasText: '뮤코펙트시럽 사용법' }).click();
    const answer = page.getByRole('list', { name: '대화' }).getByRole('listitem').filter({ hasText: '식후에 먹여 주세요.' });
    await expect(answer.getByText('Pilly', { exact: true })).toBeVisible();
    // 짧은 이름을 눌러도 서버에는 온전한 질문을 보내요.
    expect(asked).toEqual(['뮤코펙트시럽 사용법을 알려주세요.']);
    const bubble = answer.locator('[data-bubble]');
    await expect(bubble.getByRole('link', { name: /가상 문서/ })).toHaveAttribute('href', 'https://example.com/doc');
    await expect(bubble.getByText('의사, 약사와 꼭 상의해 주세요')).toBeVisible();
    await fits();
    // 답이 온 뒤에는 추천 질문까지 입력칸 위에 보여요.
    const input = page.getByRole('textbox', { name: 'Pilly Chat에게 물어보기' });
    await expect.poll(async () => {
      const last = await suggestions.last().boundingBox();
      return last.y + last.height <= (await input.boundingBox()).y;
    }).toBe(true);
    // 묻고 난 뒤에도 안내를 다시 펼칠 수 있어요.
    await expect(page.getByText('AI가 답해요. 진단이나 처방을 대신하지 않아요.').filter({ visible: true })).toBeVisible();
    await page.getByRole('button', { name: '안내 보기' }).click();
    await expect(page.getByText('질문과 처방 정보는 미국 Anthropic에 보내요. 이름이나 연락처는 적지 말아 주세요.').filter({ visible: true })).toBeVisible();
    const fold = page.getByRole('button', { name: '안내 접기' });
    await expect(fold).toHaveAttribute('aria-expanded', 'true');
    await expect(page.locator(`[id="${await fold.getAttribute('aria-controls')}"]`)).toContainText('미국 Anthropic');
  });
}

for (const width of [390, 1440]) {
  test(`Pilly Chat: 긴 대화를 읽는 중에도 대화 모두 지우기가 눌린다: ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    const s = await seedGuide();
    const at = `${s.today}T08:00:00+09:00`;
    const saved = Array.from({ length: 20 }, (_, i) => ({ id: i + 1, role: i % 2 ? 'assistant' : 'user', text: `저장된 글 ${i + 1}`, sources: [], needs_professional: false, created_at: at }));
    await fakeChat(page, saved);
    // 지운 뒤 화면이 다시 받아 갈 때는 서버처럼 빈 대화를 돌려줘요.
    await page.route('**/api/v1/children/*/chat', (r) => { saved.length = 0; return r.fulfill({ status: 204 }); });
    await openHome(page, s);
    await page.goto('/chat');
    await expect(page.getByText('저장된 글 20', { exact: true })).toBeInViewport();
    await page.getByRole('button', { name: '대화 모두 지우기' }).click({ timeout: 5000 });
    await page.getByRole('alertdialog', { name: '대화를 모두 지울까요?' }).getByRole('button', { name: '모두 지우기' }).click();
    await expect(page.getByRole('heading', { name: /궁금한 걸 물어보세요/ })).toBeVisible();
    await expect(page.getByText(/저장된 글/)).toHaveCount(0);
  });
}

test('Pilly Chat: 가이드가 없으면 물어볼 수 없다고 알린다', async ({ page }) => {
  await openHome(page, await seed());
  await page.goto('/chat');
  await expect(page.getByRole('heading', { name: /아직 등록된\s*복약 가이드가 없어요/ })).toBeVisible();
  await expect(page.getByText('처방전을 등록하고 복약 가이드를 생성한 후 이용해 주세요.')).toBeVisible();
  await expect(page.getByRole('textbox', { name: 'Pilly Chat에게 물어보기' })).toBeDisabled();
  await expect(page.getByRole('button', { name: '대화 모두 지우기' })).toHaveCount(0);
});

/** 이 브라우저의 알림 상태를 정해요. on: 이미 알림을 켠 기기 */
const pushState = (page, permission, on = false) => page.addInitScript(([value, subscribed]) => {
  Object.defineProperty(Notification, 'permission', { get: () => value });
  ServiceWorkerContainer.prototype.getRegistration = async () => ({ pushManager: { getSubscription: async () => (subscribed ? {} : null) } });
}, [permission, on]);

for (const width of [390, 1440]) {
  test(`MY: 내 정보가 머리에 있고 카드가 정한 순서로 나온다: ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    const s = await seed();
    await openHome(page, s);
    await page.goto('/my');
    const me = page.locator('[data-app-hero]').getByRole('button', { name: new RegExp(s.owner.email) });
    await expect(me).toContainText('주보호자');
    await expect(main(page).getByRole('heading', { level: 2 })).toHaveText([/^아이\s*2$/, '돌봄', '알림', '설정 및 계정']);
    expect(await darkOnOlive(page)).toEqual([]);
    await me.click({ timeout: 5000 });
    const info = page.getByRole('dialog', { name: '내 정보' });
    await expect(info.getByText('010-0000-0000')).toHaveCSS('color', 'rgb(48, 41, 35)');
    await page.keyboard.press('Escape');
    await expect(info).toHaveCount(0);
    for (const [path, title] of [['/my/alarms', '복약 알림'], ['/my/privacy', '개인정보 및 동의 내역']]) {
      await page.goto(path);
      const hero = page.locator('[data-app-hero]');
      await expect(hero.getByRole('heading', { name: title, level: 1 })).toBeVisible();
      await expect(main(page).getByRole('heading', { name: '가온' })).toBeVisible();
      await expectOverlap(page);
      expect(await darkOnOlive(page), path).toEqual([]);
      await noSideScroll(page);
      await hero.getByRole('button', { name: '뒤로' }).click({ timeout: 5000 });
      await expect(page).toHaveURL(/\/my$/);
    }
  });
}

test('MY: 내 정보에서 이름과 전화번호를 고치면 다시 열어도 남아 있다', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const s = await seed();
  await openHome(page, s);
  await page.goto('/my');
  const me = page.locator('[data-app-hero]').getByRole('button', { name: new RegExp(s.owner.email) });
  await me.click({ timeout: 5000 });
  await page.getByRole('dialog', { name: '내 정보' }).getByRole('button', { name: '수정' }).click();
  const edit = page.getByRole('dialog', { name: '내 정보 수정' });
  await edit.getByLabel('이름').fill('새이름');
  await edit.getByLabel('전화번호').fill('02-123-4567');
  await edit.getByRole('button', { name: '저장' }).click();
  await expect(edit).toContainText('올바른 휴대폰 번호를 입력해 주세요.');
  await edit.getByLabel('전화번호').fill('010-9876-5432');
  await edit.getByRole('button', { name: '저장' }).click();
  await expect(edit).toHaveCount(0);
  await expect(page.getByRole('dialog', { name: '내 정보' })).toContainText('010-9876-5432');
  await page.reload();
  await expect(me).toContainText('새이름');
});

const DEVICE_SWITCH = '휴대폰으로 복약 알림 받기';

test('MY: 켠 기기는 스위치가 켜져 있고, 미리보기와 테스트 알림은 복약 알림 화면에 있다', async ({ page }) => {
  await pushState(page, 'granted', true);
  await page.route('**/api/v1/push/test', (r) => r.fulfill({ json: { sent: 1 } }));
  await openHome(page, await seed());
  await page.goto('/my');
  await expect(main(page).getByRole('switch', { name: DEVICE_SWITCH })).toBeChecked();
  await main(page).getByRole('button', { name: /^복약 알림/ }).click();
  await expect(page.getByRole('heading', { name: '이 기기 알림' })).toBeVisible();
  // 고르기 전에는 이름을 숨기고, 보호자가 고른 것은 다시 열어도 남아요.
  const preview = (name) => main(page).getByRole('radiogroup', { name: '알림에 보일 내용' }).getByRole('radio', { name });
  await expect(preview('모두 숨기기')).toBeChecked();
  await expect(main(page)).not.toContainText('잠금 화면에도 아이 이름이 보여요.');
  await preview('이름만').click();
  await expect(preview('이름만')).toBeChecked();
  await expect(main(page)).toContainText('잠금 화면에도 아이 이름이 보여요.');
  await page.reload();
  await expect(preview('이름만')).toBeChecked();
  await main(page).getByRole('button', { name: '테스트 알림 보내기' }).click();
  await expect(main(page).getByRole('status').filter({ hasText: '테스트 알림을 보냈어요.' })).toBeVisible();
});

test('MY: 꺼진 기기는 무엇을 허용할지 알려 주고, 차단된 기기는 푸는 방법을 보여 준다', async ({ page }) => {
  await pushState(page, 'default');
  await openHome(page, await seed());
  await page.goto('/my');
  const device = main(page).getByRole('switch', { name: DEVICE_SWITCH });
  await expect(device).toBeEnabled();
  await expect(device).not.toBeChecked();
  await expect(main(page)).toContainText('다음 창에서 "허용"을 눌러 주세요.');
  await page.goto('/my/alarms');
  await expect(main(page)).toContainText('를 켜면 미리보기와 테스트를 할 수 있어요.');
  await pushState(page, 'denied');
  await page.goto('/my');
  await expect(main(page)).toContainText('알림이 차단돼 있어요');
  await expect(main(page)).toContainText('이 화면을 새로 고쳐 주세요.');
  await expect(device).toBeDisabled();
  // 켤 수 없는 스위치를 켜라고 하지 않고, 푸는 방법을 보여 줘요.
  await page.goto('/my/alarms');
  await expect(main(page)).toContainText('알림이 차단돼 있어요');
  await expect(main(page)).not.toContainText('를 켜면 미리보기와 테스트를 할 수 있어요.');
});

const openBell = async (page) => {
  await page.getByRole('button', { name: /^알림( [0-9]+개)?$/ }).click();
  return page.getByRole('dialog', { name: '알림' });
};

test('알림함에는 복약 체크 버튼이 없다', async ({ page }) => {
  await openHome(page, await seed());
  const bell = await openBell(page);
  await expect(bell.getByRole('region', { name: '가온 알림' }).getByRole('button', { name: /^아침 약/ })).toBeVisible();
  await expect(bell.getByRole('button', { name: /(먹였어요|발랐어요|챙겼어요|사용했어요)$/ })).toHaveCount(0);
});

test('알림함: 다른 아이를 보고 있어도 알림을 누르면 그 아이의 홈으로 간다', async ({ page }) => {
  await openHome(page, await seed());
  await switchChild(page, '나래');
  await page.getByRole('banner').first().getByRole('button', { name: 'MY', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'MY', level: 1 })).toBeVisible();
  await openFromBell(page, '가온', '아침');
  await expect(page.getByRole('button', { name: '아이 바꾸기, 지금은 가온' })).toBeVisible();
  await expect(slotTab(page, '아침')).toBeVisible();
});

test('알림함: 휴대폰 알림은 스위치 하나이고, 차단된 기기는 푸는 방법을 보여 준다', async ({ page }) => {
  await pushState(page, 'granted', true);
  const s = await seed();
  await openHome(page, s);
  const bell = await openBell(page);
  const device = bell.getByRole('switch', { name: DEVICE_SWITCH });
  await expect(device).toBeChecked();
  await expect(bell.getByRole('switch')).toHaveCount(1);
  await expect(bell.getByRole('button', { name: '테스트 알림 보내기' })).toHaveCount(0);
  await pushState(page, 'default');
  await page.goto('/home');
  await openBell(page);
  await expect(device).toBeEnabled();
  await expect(bell).toContainText('다음 창에서 "허용"을 눌러 주세요.');
  await pushState(page, 'denied');
  await page.goto('/home');
  await openBell(page);
  await expect(device).toBeDisabled();
  await expect(bell).toContainText('이 화면을 새로 고쳐 주세요.');
  await expect(bell.getByText('알림이 차단돼 있어요')).toHaveCount(1);
});

test('알림함: 알림함에서 알림을 끄면 MY의 스위치도 함께 꺼진다', async ({ page }) => {
  await page.addInitScript(() => {
    let on = true;
    Object.defineProperty(Notification, 'permission', { get: () => 'granted' });
    const subscription = { endpoint: 'https://push.test/1', toJSON: () => ({}), unsubscribe: async () => { on = false; return true; } };
    ServiceWorkerContainer.prototype.getRegistration = async () => ({ pushManager: { getSubscription: async () => (on ? subscription : null) } });
  });
  await page.route('**/api/v1/push/**', (r) => r.fulfill({ json: {} }));
  await openHome(page, await seed());
  await page.goto('/my');
  const device = main(page).getByRole('switch', { name: DEVICE_SWITCH });
  await expect(device).toBeChecked();
  const bell = await openBell(page);
  await bell.getByRole('switch', { name: DEVICE_SWITCH }).click();
  await expect(bell.getByRole('status')).toHaveText('이 기기의 알림을 껐어요.');
  await expect(bell.getByRole('switch', { name: DEVICE_SWITCH })).not.toBeChecked();
  await expect(device).not.toBeChecked();
});

// ── 나머지 화면: 화면마다 여는 방법은 screens.mjs에 있어요
for (const [name, title, open] of SCREENS) {
  test(`나머지 화면: ${name}, 올리브 머리 하나로 시작하고 옆으로 밀리지 않는다`, async ({ page }) => {
    const s = await seed();
    await page.setViewportSize({ width: 390, height: 844 });
    await open(page, s);
    if (title) {
      const hero = page.locator('[data-app-hero]');
      await expect(hero.getByRole('heading', { name: title, level: 1 })).toBeVisible();
      await expect(hero).toHaveCount(1);
    }
    for (const width of [320, 1440]) {
      await page.setViewportSize({ width, height: 844 });
      await noSideScroll(page);
      if (title) {
        await expect(page.locator('[data-app-hero]')).toBeVisible();
        expect(await darkOnOlive(page), `${name} ${width}px`).toEqual([]);
      }
    }
    await expect(page.getByText(/선생님님|PIN를/)).toHaveCount(0);
  });
}

test('첫 화면: 로그인에는 카카오 버튼이 있고 회원가입에는 없다', async ({ page }) => {
  const kakao = page.getByRole('button', { name: /카카오/ });
  const open = Object.fromEntries(SCREENS.map(([name, , fn]) => [name, fn]));
  await open['회원가입'](page);
  await expect(kakao).toHaveCount(0);
  await open['로그인'](page);
  await expect(kakao).toBeVisible();
});

test('첫 화면: 앱 주소로 들어오거나 로그인이 풀리면 이메일 칸이 바로 보이고, 새 방문은 소개가 먼저 보인다', async ({ page }) => {
  const s = await seed();
  await page.goto('/');
  await expect(page.getByRole('heading', { name: /처방전 한 장이면/ })).toBeVisible();
  await expect(page.getByLabel('이메일')).toHaveCount(0);
  await openLoginForm(page);
  await page.goBack();
  await expect(page.getByRole('heading', { name: /처방전 한 장이면/ })).toBeVisible();
  await page.goto('/login?reason=expired');
  await expect(page.getByLabel('이메일')).toBeVisible();
  await page.goto('/share');
  await page.getByLabel('이메일').fill(s.owner.email);
  await page.getByLabel('비밀번호').fill(s.password);
  await page.getByRole('button', { name: '로그인', exact: true }).click();
  await expect(page).toHaveURL(/\/home$/);
});

test('비밀번호 다시 정하기: 번호를 확인하면 새 비밀번호 칸이 나오고, 바꾸면 로그인 화면으로 돌아오고 이메일이 남아 있다', async ({ page }) => {
  const sent = [];
  const answers = [{ json: { resend_after_seconds: 60 } }, { json: { reset_token: 'token' } }, { status: 204 }];
  await page.route(/\/api\/v1\/auth\/password-reset/, async (route) => {
    sent.push(route.request().postDataJSON());
    await route.fulfill(answers[sent.length - 1]);
  });
  await page.goto('/login');
  await openLoginForm(page);
  await page.getByLabel('이메일').fill('parent@example.com');
  await page.getByRole('button', { name: '비밀번호를 잊으셨나요?' }).click();
  await page.getByRole('button', { name: '인증번호 받기' }).click();
  await expect(page.getByLabel('새 비밀번호', { exact: true })).toHaveCount(0);
  await page.getByLabel('인증번호').fill('123456');
  await page.getByRole('button', { name: '확인', exact: true }).click();
  await page.getByLabel('새 비밀번호', { exact: true }).fill('Brandnew1!');
  await page.getByLabel('새 비밀번호 확인').fill('Brandnew1?');
  await page.getByRole('button', { name: '비밀번호 바꾸기' }).click();
  await expect(page.getByRole('alert')).toContainText('서로 달라요');
  await page.getByLabel('새 비밀번호 확인').fill('Brandnew1!');
  await page.getByRole('button', { name: '비밀번호 바꾸기' }).click();
  await expect(page.getByText('비밀번호를 바꿨어요. 새 비밀번호로 로그인해 주세요.')).toBeVisible();
  await expect(page.getByLabel('이메일')).toHaveValue('parent@example.com');
  expect(sent).toEqual([
    { email: 'parent@example.com' },
    { email: 'parent@example.com', code: '123456' },
    { email: 'parent@example.com', reset_token: 'token', new_password: 'Brandnew1!' },
  ]);
});

test('카카오 시작: 두 갈래로 이어지고, 그만두면 로그인 칸으로 돌아온다', async ({ page }) => {
  const open = Object.fromEntries(SCREENS.map(([name, , fn]) => [name, fn]));
  await open['카카오 시작'](page);
  await page.getByRole('button', { name: /^기존 계정 연결하기/ }).click();
  await expect(page.getByRole('heading', { name: '카카오 계정 연결' })).toBeVisible();
  await expect(page.getByRole('button', { name: '카카오 계정 연결하기' })).toBeVisible();
  await page.getByRole('button', { name: '카카오 인증 취소' }).click();
  await expect(page.getByRole('button', { name: '카카오 로그인' })).toBeVisible();

  await open['카카오 시작'](page);
  await page.getByRole('button', { name: /^새로운 회원으로 가입하기/ }).click();
  await page.getByLabel('전체 동의하기').check();
  await page.getByRole('button', { name: '동의하고 계속하기' }).click();
  await expect(page.getByRole('heading', { name: '회원가입' })).toBeVisible();
  await expect(page.getByRole('button', { name: '카카오 인증 취소' })).toBeVisible();
  await page.getByRole('button', { name: '뒤로' }).click();
  await expect(page.getByRole('heading', { name: '카카오 인증이 완료되었어요!' })).toBeVisible();
  await page.getByRole('button', { name: '로그인 화면으로 돌아가기' }).click();
  await expect(page.getByLabel('이메일')).toBeVisible();
});

test('함께 돌보기: 초대 링크를 만들면 보낸 초대 창이 열리고, 닫았다 다시 열어도 같은 링크와 PIN이 있다', async ({ page }) => {
  const s = await seed();
  await openHome(page, s);
  await page.clock.setSystemTime(new Date()); // 링크와 PIN의 남은 시간은 서버의 실제 시각에서 계산해요
  await page.goto('/share');
  await main(page).getByRole('button', { name: '초대 링크 만들기' }).click();
  const sent = page.getByRole('dialog', { name: '보낸 초대' });
  const link = await sent.getByLabel('초대 링크', { exact: true }).inputValue();
  const pin = (await sent.innerText()).match(/\b\d{3}\s?\d{3}\b/)[0];
  for (const button of ['초대 링크 복사하기', 'PIN 복사하기', '이 초대 취소', '링크 바꾸기']) await expect(sent.getByRole('button', { name: button })).toBeVisible();
  await expect(sent.getByRole('img', { name: /초대 QR코드/ })).toBeVisible();
  await sent.getByRole('button', { name: 'PIN 복사하기' }).click();
  await expect(page.getByText(/PIN을 (복사했어요|직접 복사해)/).first()).toBeVisible();
  await sent.getByRole('button', { name: '닫기' }).first().click();
  await expect(sent).toBeHidden();
  await main(page).getByRole('button', { name: /보낸 초대/ }).first().click();
  await expect(sent.getByLabel('초대 링크', { exact: true })).toHaveValue(link);
  await expect(sent).toContainText(pin);
  await sent.getByRole('button', { name: '이 초대 취소' }).click();
  await expect(main(page).getByRole('button', { name: '초대 링크 만들기' })).toBeVisible();
});

test('복약 돌보미: 이름이 님으로 끝나도 님을 한 번만 붙이고, 먹였다고 남기면 저장된다', async ({ page }) => {
  const s = await seed();
  await openHelper(page, s, '돌봄 선생님');
  await expect(page.getByText(/다른 분이 먹였다고 남긴 기록은/)).toHaveCount(0);
  await page.getByRole('button', { name: '아침 약 먹였어요' }).click();
  await page.getByRole('alertdialog', { name: '아침 약을 먹였나요?' }).getByRole('button', { name: '먹였어요', exact: true }).click();
  await expect.poll(() => savedGiven(s.prescriptions[0], '아침')).toBe(true);
  await expect(page.getByRole('heading', { name: '돌봄 선생님, 안녕하세요!' })).toBeVisible();
});

test('투약의뢰서: 보관 방법을 확인하는 단계는 없고 문서의 보관 칸은 남는다', async ({ page }) => {
  const s = await seed();
  await openHome(page, s);
  await page.goto('/medication-request');
  await main(page).getByRole('button', { name: /^점심 맡길 수 있는 약/ }).click();
  await expect(page.getByText(/보관 방법을 (약봉투로 )?확인했/)).toHaveCount(0);
  await expect(page.getByText('보관 방법을 확인해 주세요.')).toHaveCount(0);
  const { request_id: id } = await makeRequest(s);
  await page.goto(`/medication-request/result?id=${id}`);
  await expect(main(page).getByText(/보관/).first()).toBeVisible();
});

test('투약확인서: 보낸 뒤 두 탭이 결과와 의뢰 내용을 따로 보여 준다', async ({ page }) => {
  const s = await seed();
  await openTeacher(page, s);
  await expect(page.getByRole('radiogroup')).toHaveCount(s.prescriptions[0].medication_ids.length);
  for (const group of await page.getByRole('radiogroup').all()) await group.getByRole('radio', { name: '투약 완료' }).click();
  for (const time of await page.getByLabel(/실제 투약 시간/).all()) await time.fill('00:00');
  await page.getByLabel(/특이사항/).fill('먹은 뒤 잘 놀았어요');
  await page.getByLabel(/담당 교사 이름/).fill('가상교사');
  const canvas = page.getByLabel(/교사 서명/).first();
  await canvas.scrollIntoViewIfNeeded();
  const pad = await canvas.boundingBox();
  await page.mouse.move(pad.x + 20, pad.y + 20);
  await page.mouse.down();
  await page.mouse.move(pad.x + 90, pad.y + 50, { steps: 5 });
  await page.mouse.up();
  await page.getByRole('button', { name: '보호자에게 결과 보내기' }).click();

  const sent = page.getByRole('tab', { name: '보낸 투약확인서' });
  await expect(sent).toHaveAttribute('aria-selected', 'true');
  const body = page.locator('main');
  await expect(body.getByText('먹은 뒤 잘 놀았어요').filter({ visible: true }).first()).toBeVisible();
  await expect(body.getByText(/가상교사/).filter({ visible: true }).first()).toBeVisible();
  await expect(body.getByText(/가상보호자/).filter({ visible: true })).toHaveCount(0);

  await page.getByRole('tab', { name: '보호자 의뢰서 보기' }).click();
  await expect(body.getByText(/가상보호자/).filter({ visible: true }).first()).toBeVisible();
  await expect(body.getByText('콧물').filter({ visible: true }).first()).toBeVisible();
  await expect(body.getByText(/먹은 뒤 잘 놀았어요|가상교사|기다리는 중/).filter({ visible: true })).toHaveCount(0);
});
