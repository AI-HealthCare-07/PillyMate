import { api, expect, main, openHome, openLoginForm } from './helpers.mjs';

// 새 디자인을 입힌 화면을 여는 방법. 주소만 열면 다른 화면으로 넘어가는 곳이 있어서, 화면마다 준비 자료와 여는 순서를 적어요.

export const SIGN = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==';

const ok = async (response) => {
  expect(response.ok, `${response.url} ${await response.clone().text()}`).toBe(true);
  return response.json();
};
const post = async (path, account, body) => ok(await api(path, account, { method: 'POST', body: body && JSON.stringify(body) }));

/** 앱 안에서 넘겨받는 값(location.state)을 넣고 주소를 열어요. */
export async function openWith(page, path, state) {
  await page.evaluate(([to, usr]) => window.history.replaceState({ usr, key: 'e2e', idx: 0 }, '', to), [path, state]);
  await page.reload();
}

/** item: { medication_id, slot, date }를 주면 그 약 하나만 맡겨요. 같은 약을 같은 날 같은 때로 두 번 맡길 수는 없어요. */
export const makeRequest = async (s, item) => post(`/children/${s.children['가온']}/medication-requests`, s.owner, {
  request_date: item?.date ?? s.today, daycare_name: '가상어린이집', symptom: '콧물', guardian_name: '가상보호자', guardian_phone: '010-0000-0000', guardian_signature: SIGN,
  items: item
    ? [{ medication_id: item.medication_id, slot: item.slot, request_time: '13:00' }]
    : s.prescriptions[0].medication_ids.map((id) => ({ medication_id: id, slot: '점심', request_time: '13:00' })),
});
export const makeHelperShare = async (s, label = '돌봄 선생님') => post(`/children/${s.children['가온']}/temporary-shares`, s.owner, {
  label, share_date: s.today, items: s.prescriptions[0].medication_ids.map((id) => ({ medication_id: id, slot: '아침' })),
});
export const makeInvite = async (s) => post('/caregivers/invites', s.owner, { child_ids: [s.children['나래']] });
export const makeGuideOf = async (s) => post(`/prescriptions/${s.prescriptions[0].id}/guide`, s.owner);

/**
 * 복약 돌보미 화면. 링크를 열고 PIN을 넣어요.
 * 서버는 보호자 앱 주소(FRONTEND_BASE_URL)에서 온 요청만 받아요. 테스트 화면은 주소가 달라서, 공유 링크에 적힌 주소로 바꿔 보내요.
 */
export async function openHelper(page, s, label) {
  const share = await makeHelperShare(s, label);
  const url = new URL(share.share_url);
  await page.route('**/api/v1/shared/temporary-shares/**', async (r) =>
    r.fulfill({ response: await r.fetch({ headers: { ...r.request().headers(), origin: url.origin } }) }));
  await page.goto(`${url.pathname}${url.hash}`);
  await page.getByLabel('인증 PIN').fill(share.pin);
  await page.getByRole('button', { name: '복약 정보 확인하기' }).click();
  await expect(page.getByRole('button', { name: '최신 복약 기록 확인하기' })).toBeVisible();
  return share;
}

/** 어린이집 선생님 화면. 서버가 투약 시간을 실제 시각과 견주므로 화면 시계를 바꾸지 않아요. */
export async function openTeacher(page, s) {
  const request = await makeRequest(s);
  await page.goto(`/share/medication-request#${request.share_token}`);
  return request;
}

/** 가이드가 없는 처방의 가이드 만들기를 건강기록에서 눌러요. */
async function startGuide(page, s) {
  await openHome(page, s);
  await page.goto('/history?tab=health');
  await main(page).getByRole('button', { name: /가이드 만들기/ }).first().click();
}

/** 응답을 보내지 않고 붙잡아 둬요. */
const hold = (page, url, method) => page.route(url, (route) => (route.request().method() === method ? undefined : route.continue()));

/**
 * [이름, 화면 고유의 제목, 여는 방법(page, s)]. 제목은 올리브 머리의 h1이에요.
 * 읽는 중과 만드는 중은 서버 응답을 붙잡아 두고 봐요.
 */
export const SCREENS = [
  ['로그인', null, async (page) => {
    await page.goto('/login');
    await openLoginForm(page);
  }],
  ['약관 동의', null, async (page) => {
    await page.goto('/login');
    await page.getByRole('button', { name: '처음이에요, 가입할게요' }).click();
    await expect(page.getByRole('heading', { name: '서비스 이용 동의' })).toBeVisible();
  }],
  ['회원가입', null, async (page) => {
    await page.goto('/login');
    await page.getByRole('button', { name: '처음이에요, 가입할게요' }).click();
    await page.getByLabel('전체 동의하기').check();
    await page.getByRole('button', { name: '동의하고 계속하기' }).click();
    await expect(page.getByLabel('휴대폰 번호')).toBeVisible();
  }],
  ['카카오 시작', '카카오 인증이 완료되었어요!', async (page) => {
    await page.route('**/api/v1/auth/kakao/exchange', (r) => r.fulfill({ json: { status: 'signup_required' } }));
    await page.goto('/login?kakao=signup_required');
  }],
  ['아이 추가', '아이 추가', async (page, s) => {
    await openHome(page, s);
    await openWith(page, '/children/new', { consent: { guardian: true, personalInfo: true, healthInfo: true } });
  }],
  ['아이 정보 편집', '가온 정보 편집', async (page, s) => {
    await openHome(page, s);
    await page.goto('/my');
    await main(page).getByRole('button', { name: /^가온/ }).click();
    await expect(page).toHaveURL(/\/children\/edit$/);
  }],
  ['처방 읽는 중', '처방 읽는 중', async (page, s) => {
    await openHome(page, s);
    await hold(page, '**/api/v1/prescriptions', 'POST');
    await page.goto('/upload');
    await page.getByText('가온의 처방전이 맞아요').filter({ visible: true }).click();
    await page.locator('input[type=file]').last().setInputFiles(new URL('../fixtures/mock_photo.png', import.meta.url).pathname);
    await page.getByRole('button', { name: '처방 내용 읽기' }).last().click();
    await expect(page).toHaveURL(/\/upload\/reading$/);
  }],
  ['가이드 만드는 중', '가이드 만드는 중', async (page, s) => {
    await hold(page, '**/api/v1/prescriptions/*/guide', 'POST');
    await startGuide(page, s);
  }],
  ['가이드 실패', '가이드를 만들지 못했어요', async (page, s) => {
    await page.route('**/api/v1/prescriptions/*/guide', (r) => (r.request().method() === 'POST' ? r.fulfill({ status: 500, json: { detail: '실패' } }) : r.continue()));
    await startGuide(page, s);
  }],
  ['가이드 상세', /감기/, async (page, s) => {
    await makeGuideOf(s);
    await openHome(page, s);
    await page.goto('/history?tab=guides');
    // 넓은 화면은 오른쪽 칸에 바로 보여 주고, 좁은 화면만 가이드 화면으로 가요. 화면 자체는 좁은 폭에서 열어 봐요.
    const { width, height } = page.viewportSize();
    await page.setViewportSize({ width: 390, height });
    await page.getByRole('main').last().getByRole('button', { name: /가상의원/ }).first().click();
    await expect(page).toHaveURL(/\/guide$/);
    await page.getByRole('button', { name: '나중에 할게요' }).click({ timeout: 2_000 }).catch(() => {});
    await page.setViewportSize({ width, height });
  }],
  ['함께 돌보기', '함께 돌보기', async (page, s) => {
    await openHome(page, s);
    await page.goto('/share');
  }],
  ['공유 초대', '공유 초대', async (page, s) => {
    const url = new URL((await makeInvite(s)).invite_url);
    await openHome(page, s, s.helper);
    await page.goto(`${url.pathname}${url.hash}`);
    await expect(page.getByLabel('인증 PIN 6자리')).toBeVisible();
  }],
  ['복약 돌보미', '돌봄 선생님, 안녕하세요!', async (page, s) => { await openHelper(page, s); }],
  ['투약의뢰서 만들기', '투약의뢰서 만들기', async (page, s) => {
    await openHome(page, s);
    await page.goto('/medication-request');
  }],
  ['투약의뢰서 보낸 뒤', '투약의뢰서를 보냈어요', async (page, s) => {
    const created = await makeRequest(s);
    await openHome(page, s);
    await openWith(page, '/medication-request/sent', { created });
  }],
  ['투약 결과', '투약 결과', async (page, s) => {
    const { request_id: id } = await makeRequest(s);
    await openHome(page, s);
    await page.goto(`/medication-request/result?id=${id}`);
    await expect(page.getByRole('tab', { name: '출력용(A4)' })).toBeVisible();
  }],
  ['투약확인서', '투약확인서 작성 (교사용)', async (page, s) => {
    await openTeacher(page, s);
    await expect(page.getByRole('tab', { name: '보호자 의뢰서 보기' })).toBeVisible();
  }],
  ['회원 탈퇴', '회원 탈퇴', async (page, s) => {
    await openHome(page, s);
    await page.goto('/account/withdraw');
  }],
];
