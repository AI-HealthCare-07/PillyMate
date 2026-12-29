import { readFile } from 'node:fs/promises';
import { expect, test as base } from '@playwright/test';
import { API_URL } from '../playwright.config.mjs';

export { expect };

/** 화면 오류와 실패한 요청을 모아, 테스트가 실패하면 결과에 붙여요. */
export const test = base.extend({
  page: async ({ page }, use, info) => {
    const log = collectErrors(page);
    await use(page);
    if (info.status !== info.expectedStatus) await info.attach('화면 오류 기록', { body: log.join('\n') || '오류 없음', contentType: 'text/plain' });
  },
});

export function collectErrors(page) {
  const log = [];
  page.on('console', (m) => m.type() === 'error' && log.push(`console ${m.text()}`));
  page.on('pageerror', (e) => log.push(`pageerror ${e.message}`));
  page.on('response', (r) => r.status() >= 400 && log.push(`HTTP ${r.status()} ${r.request().method()} ${new URL(r.url()).pathname}`));
  return log;
}

/** 날짜(YYYY-MM-DD)에서 days만큼 뒤의 날 */
export const addDays = (day, days) => new Date(Date.parse(day) + days * 86_400_000).toISOString().slice(0, 10);
export const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/* ── 서버 ── */
const json = async (response) => {
  if (!response.ok) throw new Error(`${response.status} ${response.url}`);
  return response.json();
};
/** 준비한 날(today)을 처방에도 적어요. 화면 시계는 그날에 멈춰 있어서, 테스트 도중 자정이 지나도 기록은 그날로 저장돼요. */
export const seed = async (prescriptions = 1) => {
  const s = await json(await fetch(`${API_URL}/e2e/seed?prescriptions=${prescriptions}`, { method: 'POST' }));
  return { ...s, prescriptions: s.prescriptions.map((p) => ({ ...p, today: s.today })) };
};
/** DB에 저장된 약·복약 기록과 모의 LLM 호출 수 */
export const stored = async (prescriptionId) => json(await fetch(`${API_URL}/e2e/prescriptions/${prescriptionId}`));
/** 그날(기본은 준비한 날) 그 먹는 때에 먹임으로 저장된 약의 수. 취소·저장 실패 뒤에는 0인지 봐요(약 하나만 남아도 잡아요). */
export const savedCount = async (prescription, slot, date = prescription.today) =>
  (await stored(prescription.id)).doses.filter((d) => d.date === date && d.slot === slot && d.is_taken).length;
/** 그 먹는 때의 약이 모두 먹임으로 저장됐는지 */
export const savedGiven = async (prescription, slot, date) =>
  (await savedCount(prescription, slot, date)) === prescription.medication_ids.length;
export const api = (path, account, options = {}) =>
  fetch(`${API_URL}/api/v1${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${account.token}` },
  });
export const doseBody = (s, prescription, slot, given) =>
  JSON.stringify({ dose_date: s.today, items: prescription.medication_ids.map((id) => ({ medication_id: id, slot, is_taken: given })) });

/* ── 화면 ── */
/** 첫 화면에서 로그인을 눌러 이메일 칸을 열어요. */
export async function openLoginForm(page) {
  await page.getByRole('button', { name: '로그인', exact: true }).click();
  await expect(page.getByLabel('이메일')).toBeVisible();
}

export async function loginOnScreen(page, s) {
  await page.goto('/login');
  await openLoginForm(page);
  await page.getByLabel('이메일').fill(s.owner.email);
  await page.getByLabel('비밀번호').fill(s.password);
  await page.getByRole('button', { name: '로그인', exact: true }).click();
  await expect(page.getByRole('heading', { name: /의 하루/ })).toBeVisible({ timeout: 15_000 });
}

/** 로그인 화면을 거치지 않고 홈을 열어요. 시각을 주지 않으면 아침 알림이 온 뒤인 오전 9시로 맞춰요. */
export async function openHome(page, s, account = s.owner, time = '09:00') {
  await page.clock.install({ time: new Date(`${s.today}T${time}:00+09:00`) });
  await page.addInitScript((token) => localStorage.setItem('access_token', token), account.token);
  await page.goto('/home');
  await expect(slotTab(page, '아침')).toBeVisible({ timeout: 15_000 });
}

export async function switchChild(page, name) {
  await page.getByRole('button', { name: /아이 바꾸기, 지금은/ }).click();
  // 넓은 화면은 상단 바의 메뉴, 좁은 화면은 아래에서 올라오는 창이에요.
  await page.getByRole('dialog', { name: /아이 선택과 메뉴|누구의 약을 볼까요/ }).getByRole('button', { name: new RegExp(`^${name}`) }).click();
  await expect(page.getByRole('button', { name: `아이 바꾸기, 지금은 ${name}` })).toBeVisible();
}

export async function uploadPrescription(page, childName) {
  await page.getByRole('navigation', { name: '주요 메뉴' }).getByRole('button', { name: '처방 올리기' }).click();
  // 이름 확인 칸은 모바일·데스크톱 자리에 하나씩 있고, 화면 너비에 맞는 하나만 보여요.
  await page.getByText(`${childName}의 처방전이 맞아요`).filter({ visible: true }).click();
  await page.locator('input[type=file]').last().setInputFiles(new URL('../fixtures/mock_photo.png', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1'));
  await page.getByRole('button', { name: '처방 내용 읽기' }).last().click();
  await expect(page.getByRole('heading', { name: '부스코판당의정' })).toBeVisible({ timeout: 20_000 });
}

/** 부스코판에 '필요할 때만 써요'라고 답해요. 답하기 전에는 등록 버튼이 꺼져 있어요. */
export const answerPrn = (page) =>
  page.getByRole('radiogroup', { name: /부스코판당의정 필요할 때만/ }).getByRole('radio', { name: '필요할 때만 써요' }).click();

/** 확인 화면에서 다시 찍기. again: '읽은 결과 지우고 다시 찍기' 또는 '남겨 두고 다시 찍기' */
export async function retake(page, again) {
  await page.getByRole('button', { name: '다시 찍기', exact: true }).filter({ visible: true }).click();
  await page.getByRole('alertdialog', { name: '다시 찍을까요?' }).getByRole('button', { name: again }).click();
  await expect(page).toHaveURL(/\/upload$/);
}

/** 화면을 거치지 않고 기저질환을 적은 처방을 올려요(확인 전). 바꾸기 전 앱에서 올린 처방과 같은 상태예요. */
export async function registerWithNote(s, childName, note) {
  const form = new FormData();
  form.append('child_id', String(s.children[childName]));
  form.append('source_type', 'PRESCRIPTION');
  form.append('symptom_notes', note);
  form.append('image', new Blob([await readFile(new URL('../fixtures/mock_photo.png', import.meta.url))], { type: 'image/png' }), 'mock_photo.png');
  const response = await fetch(`${API_URL}/api/v1/prescriptions`, { method: 'POST', headers: { Authorization: `Bearer ${s.owner.token}` }, body: form });
  return (await json(response)).prescription_id;
}

/** 처방을 등록하고 { 처방 번호, 요청 본문 }을 돌려줘요. */
export async function confirmPrescription(page) {
  await page.getByRole('button', { name: '달라요' }).click();
  const sent = page.waitForResponse((r) => r.request().method() === 'PUT' && r.url().endsWith('/confirm'));
  await page.getByRole('button', { name: /처방 등록하기/ }).last().click();
  const response = await sent;
  expect(response.status()).toBe(200);
  return { id: Number(response.url().match(/prescriptions\/(\d+)\/confirm/)[1]), body: response.request().postDataJSON() };
}

export async function makeGuide(page) {
  await page.getByRole('button', { name: /만들기/ }).filter({ hasNotText: '나중' }).last().click();
  await expect(page).toHaveURL(/\/guide$/, { timeout: 20_000 });
  await page.getByRole('button', { name: '나중에 할게요' }).click({ timeout: 3_000 }).catch(() => {});
}

export const main = (page) => page.getByRole('main').last();
export const slots = (page) => page.getByRole('region', { name: '먹는 때별 약' });
export const slotTab = (page, slot) => slots(page).getByRole('tab', { name: new RegExp(`^${slot},`) });
/** 먹는 때 탭의 '✓ 먹였어요' 표시. 카드가 앞에 나와 있지 않아도 볼 수 있어요. */
export const doneTab = (page, slot) => slots(page).getByRole('tab', { name: new RegExp(`^${slot}, ✓`) });
const slotCard = async (page, slot) => {
  await slotTab(page, slot).click();
  const card = page.getByRole('tabpanel').filter({ has: page.getByRole('heading', { name: new RegExp(`${slot} 약`) }) });
  await expect(card).toBeVisible();
  return card;
};
export const giveOnHome = async (page, slot) => (await slotCard(page, slot)).getByRole('button', { name: /먹였어요$/ }).last().click();
/** 저장이 끝나면 다음 카드로 넘어가서, 넘어간 뒤 그 카드를 다시 골라 취소해요. */
export const cancelOnHome = (page, slot) => expect(async () => {
  await (await slotCard(page, slot)).getByRole('button', { name: '전체 체크 취소' }).click({ timeout: 1_000 });
}).toPass({ timeout: 8_000 });
/** 화면 아래 안내가 ms 안에 한 번이라도 떴는지. 잠깐 떴다 사라지는 안내를 놓치지 않게 누르기 전에 불러요. */
export const appears = (page, text, ms) => page.getByText(text).first().waitFor({ timeout: ms }).then(() => true, () => false);
/** 알림함에서 그 아이의 알림을 눌러 홈으로 가요. 알림함에는 체크 버튼이 없어서 체크는 홈에서 해요. */
export async function openFromBell(page, child, slot) {
  await page.getByRole('button', { name: /^알림( [0-9]+개)?$/ }).click();
  await page.getByRole('region', { name: `${child} 알림` }).getByRole('button', { name: new RegExp(`^${slot} 약`) }).click();
  await expect(page).toHaveURL(/\/home$/);
}
/** 새로고침 없이 상단 메뉴로 MY에 갔다가 홈으로 돌아와요. 저장 중이라 잠긴 카드가 새로 그려져서, 저장이 끝나기 전에도 취소를 누를 수 있어요. */
export async function leaveAndReturnHome(page) {
  const header = page.getByRole('banner').first();
  await header.getByRole('button', { name: 'MY', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'MY', level: 1 })).toBeVisible();
  await header.getByRole('navigation', { name: '주요 메뉴' }).getByRole('button', { name: '홈', exact: true }).click();
  await expect(slots(page)).toBeVisible();
}

/** 몇 번째 저장 요청인지에 따라 늦추거나 끊어요. */
export async function onSave(page, handle) {
  let n = 0;
  await page.route('**/api/v1/prescriptions/*/doses', async (route) => {
    if (route.request().method() !== 'PUT') return route.continue();
    n += 1;
    return handle(route, n);
  });
}

/** 서버가 같은 해열 성분 기록이 있다고 되묻는 응답(저장하지 않음) */
export const sameIngredient = {
  status: 409,
  json: {
    detail: {
      code: 'SAME_INGREDIENT', message: '', confirm_overlap: 'h1',
      overlaps: [{ source: 'home', name: '집에 있던 해열제', ingredients: ['아세트아미노펜'], taken_at: new Date().toISOString(), checked_by_label: '보호자', slot: null, dose_date: null }],
    },
  },
};
