import { answerPrn, confirmPrescription, expect, loginOnScreen, main, makeGuide, registerWithNote, retake, savedCount, seed, slots, slotTab, stored, switchChild, test, uploadPrescription } from './helpers.mjs';

const PRN_MED = '부스코판당의정';
const PRN = { as_needed: true, daily_count: null, max_daily_count: 3 };
const pick = ({ as_needed, daily_count, max_daily_count }) => ({ as_needed, daily_count, max_daily_count });
const med = (list) => pick(list.find((m) => m.name.startsWith(PRN_MED)));

test('로그인 → 아이 선택 → 처방 등록 → 가이드 → 복약 완료 → 새로고침', async ({ page }) => {
  const s = await seed();
  await loginOnScreen(page, s);
  await switchChild(page, '나래');
  await switchChild(page, '가온');
  await uploadPrescription(page, '가온');
  await page.getByRole('radio', { name: '정해진 대로 써요' }).click();
  const { id } = await confirmPrescription(page);
  await makeGuide(page);
  await expect(page.locator('[data-app-hero]')).toContainText('한결산부인과의원');
  await expect(main(page)).toContainText(PRN_MED);
  expect((await stored(id)).llm_calls).toBe(1);

  await page.clock.install({ time: new Date(`${s.today}T09:00:00+09:00`) });
  await page.goto('/home');
  // 방금 등록한 처방만 체크해요. 먼저 있던 처방까지 한꺼번에 체크하는 경우는 dose-save의 '처방 두 개'에서 봐요.
  const give = page.getByRole('button', { name: /한결산부인과의원.* 처방 먹였어요$/ });
  const cancel = page.getByRole('button', { name: /한결산부인과의원.* 처방 체크 취소$/ });
  await slotTab(page, '아침').click();
  await give.click();
  await expect(cancel).toBeVisible();
  const morning = async () => (await stored(id)).doses.filter((d) => d.slot === '아침' && d.is_taken).length;
  await expect.poll(morning).toBe(1); // 정해진 대로 쓴다고 고른 부스코판만 정기 일정에 들어가요.
  expect(await savedCount(s.prescriptions[0], '아침')).toBe(0);
  await page.reload();
  await slotTab(page, '아침').click();
  await expect(cancel).toBeVisible();
});

test('기저질환은 확인 화면에서만 묻고 적은 값이 저장된다', async ({ page }) => {
  const s = await seed();
  await loginOnScreen(page, s);
  await page.getByRole('navigation', { name: '주요 메뉴' }).getByRole('button', { name: '처방 올리기' }).click();
  await expect(page.getByRole('heading', { name: '처방 올리기', level: 1 })).toBeVisible();
  for (const label of ['기저질환', '병명 (아는 경우)']) await expect(page.getByLabel(label, { exact: true })).toHaveCount(0);
  await expect(page.getByText('지금 보이는 증상')).toHaveCount(0);
  await uploadPrescription(page, '가온');
  const memo = page.getByLabel('기저질환', { exact: true });
  await expect(page.getByText(/버튼에 없는 현재 증상도 여기에 적을 수 있어요/)).toBeVisible();
  await memo.fill('간 질환 의심');
  await answerPrn(page); // 부스코판 질문에 '필요할 때만 써요'
  const { id, body } = await confirmPrescription(page);
  expect(body.symptom_notes).toBe('간 질환 의심');
  expect((await stored(id)).symptom_notes).toBe('간 질환 의심');
});

for (const again of ['읽은 결과 지우고 다시 찍기', '남겨 두고 다시 찍기']) {
  test(`기저질환을 적고 다시 찍어도 바로 다음 사진에는 적은 값이 남는다: ${again}`, async ({ page }) => {
    const s = await seed();
    await loginOnScreen(page, s);
    await uploadPrescription(page, '가온');
    await page.getByLabel('기저질환', { exact: true }).fill('천식이 있어요');
    await retake(page, again);
    const read = page.waitForResponse((r) => r.request().method() === 'POST' && r.url().endsWith('/api/v1/prescriptions'));
    await uploadPrescription(page, '가온');
    expect((await (await read).json()).symptom_notes).toBeNull(); // 사진 등록 요청에는 보내지 않아요
    await expect(page.getByLabel('기저질환', { exact: true })).toHaveValue('천식이 있어요');
  });
}

test('다시 찍기를 누르고 다른 화면에 다녀오면 다음 처방에 적은 값이 섞이지 않는다', async ({ page }) => {
  const s = await seed();
  await loginOnScreen(page, s);
  await uploadPrescription(page, '가온');
  await page.getByLabel('기저질환', { exact: true }).fill('천식이 있어요');
  await retake(page, '읽은 결과 지우고 다시 찍기');
  await page.getByRole('navigation', { name: '주요 메뉴' }).getByRole('button', { name: '홈' }).click();
  await expect(page).toHaveURL(/\/home$/);
  await uploadPrescription(page, '가온');
  await expect(page.getByLabel('기저질환', { exact: true })).toHaveValue('');
});

test('다시 찍기를 눌렀다가 뒤로 돌아와 비어 있는 칸을 본 뒤에는 예전 값이 다음 사진에 섞이지 않는다', async ({ page }) => {
  const s = await seed();
  await loginOnScreen(page, s);
  await uploadPrescription(page, '가온');
  const memo = page.getByLabel('기저질환', { exact: true });
  await memo.fill('천식이 있어요');
  await retake(page, '남겨 두고 다시 찍기');
  await expect(page.getByRole('heading', { name: '처방 올리기', level: 1 })).toBeVisible();
  await page.goBack();
  await expect(memo).toHaveValue('');
  await uploadPrescription(page, '가온');
  await expect(memo).toHaveValue('');
});

test('다른 아이를 골라 둔 채 다시 찍어도 원래 아이의 처방 올리기가 열리고 적은 값이 남는다', async ({ page }) => {
  const s = await seed();
  await loginOnScreen(page, s);
  await uploadPrescription(page, '가온');
  await page.getByLabel('기저질환', { exact: true }).fill('천식이 있어요');
  await page.getByRole('button', { name: /아이 바꾸기, 지금은/ }).click();
  await page.getByRole('dialog', { name: '아이 선택과 메뉴' }).getByRole('button', { name: /^나래/ }).click();
  await expect(page.getByText(/위에서 고른 아이는 나래이지만/)).toBeVisible();
  await retake(page, '읽은 결과 지우고 다시 찍기');
  await uploadPrescription(page, '가온'); // '가온의 처방전이 맞아요'를 눌러요
  await expect(page.getByLabel('기저질환', { exact: true })).toHaveValue('천식이 있어요');
});

test('적었다가 모두 지운 기저질환은 다른 화면에 다녀와도 다시 나오지 않는다', async ({ page }) => {
  const s = await seed();
  await loginOnScreen(page, s);
  await uploadPrescription(page, '가온');
  const memo = page.getByLabel('기저질환', { exact: true });
  await memo.pressSequentially('천식');
  await memo.press('Backspace');
  await memo.press('Backspace');
  await page.getByRole('navigation', { name: '주요 메뉴' }).getByRole('button', { name: '기록' }).click();
  await page.goBack(); // 새로고침 없이 같은 처방으로 돌아와요
  await expect(memo).toHaveValue('');
});

test('서버에 저장된 기저질환을 지우면 빈 값으로 저장된다', async ({ page }) => {
  // 바꾸기 전 앱에서 기저질환을 적어 올리고 아직 확인하지 않은 처방과 같은 상태예요.
  const s = await seed();
  const id = await registerWithNote(s, '가온', '천식이 있어요');
  expect((await stored(id)).symptom_notes).toBe('천식이 있어요');
  await loginOnScreen(page, s);
  await page.goto('/history?tab=health');
  await page.getByRole('button', { name: '처방 확인하기' }).first().click();
  const memo = page.getByLabel('기저질환', { exact: true });
  await expect(memo).toHaveValue('천식이 있어요');
  await memo.fill('');
  await answerPrn(page);
  const result = await confirmPrescription(page);
  expect(result.id).toBe(id);
  expect(result.body.symptom_notes).toBe('');
  expect((await stored(id)).symptom_notes).toBe('');
});

test.describe('24번 처방: 필요할 때 하루 최대 3회', () => {
  test('필요시로 고치면 요청·저장·일정이 모두 필요시', async ({ page }) => {
    const s = await seed();
    await loginOnScreen(page, s);
    await uploadPrescription(page, '가온');
    await page.getByRole('button', { name: `${PRN_MED} 고치기` }).click();
    const form = page.getByRole('form', { name: `${PRN_MED} 고치기` });
    await form.getByLabel('용법', { exact: true }).selectOption('필요시');
    await form.getByRole('button', { name: '저장' }).click();
    const { id, body } = await confirmPrescription(page);
    expect(med(body.medications)).toEqual(PRN);
    expect(med((await stored(id)).medications)).toEqual(PRN);
    await expectNoRegularSchedule(page);
  });

  test('이미 필요시인 약은 묻지 않고 부스코판만 답을 받아 등록', async ({ page }) => {
    const s = await seed();
    await loginOnScreen(page, s);
    await uploadPrescription(page, '가온');
    await expect(page.getByRole('radiogroup', { name: /필요할 때만 쓰는 약인지/ })).toHaveCount(1);
    const question = page.getByRole('radiogroup', { name: /부스코판당의정 필요할 때만/ });
    await expect(page.getByText('필요할 때만 쓰는 약인지 확인하지 않은 약이 1개 있어요.').filter({ visible: true })).toBeVisible();
    await expect(page.getByRole('button', { name: /처방 등록하기/ }).last()).toBeDisabled();
    const prn = question.getByRole('radio', { name: '필요할 때만 써요' });
    await prn.click();
    await expect(prn).toBeChecked();
    await question.getByRole('radio', { name: '정해진 대로 써요' }).click();
    await expect(prn).not.toBeChecked();
    await prn.click();
    const { id, body } = await confirmPrescription(page);
    expect(med(body.medications)).toEqual(PRN);
    expect(med((await stored(id)).medications)).toEqual(PRN);
    await expectNoRegularSchedule(page);
  });

  async function expectNoRegularSchedule(page) {
    await page.goto('/home');
    await page.reload();
    await expect(page.getByRole('region', { name: '필요할 때 쓰는 약' })).toContainText(PRN_MED);
    await expect(slots(page)).toContainText('뮤코펙트시럽');
    await expect(slots(page)).not.toContainText(PRN_MED);
  }
});
