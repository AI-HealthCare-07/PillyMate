import { confirmPrescription, expect, loginOnScreen, main, makeGuide, savedCount, seed, slots, slotTab, stored, switchChild, test, uploadPrescription } from './helpers.mjs';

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
  await expect(main(page)).toContainText('한결산부인과의원');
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

test('처방전·약봉투의 기저질환 입력 이름과 종류별 작성 값 유지', async ({ page }) => {
  const s = await seed();
  await loginOnScreen(page, s);
  await page.getByRole('navigation', { name: '주요 메뉴' }).getByRole('button', { name: '처방 올리기' }).click();
  const memo = page.getByLabel('기저질환', { exact: true });
  const source = page.getByRole('radiogroup', { name: '문서 종류' });
  await expect(memo).toBeVisible();
  await expect(page.getByText(/버튼에 없는 현재 증상도 여기에 적을 수 있어요/)).toBeVisible();
  await expect(page.getByLabel('특이사항', { exact: true })).toHaveCount(0);
  await memo.fill('간 질환 의심, 눈곱이 생겼어요');
  await source.getByRole('radio', { name: '약봉투' }).click();
  await expect(memo).toHaveValue('');
  await memo.fill('심장 수술 병력이 있어요');
  await source.getByRole('radio', { name: '처방전' }).click();
  await expect(memo).toHaveValue('간 질환 의심, 눈곱이 생겼어요');
  await source.getByRole('radio', { name: '약봉투' }).click();
  await expect(memo).toHaveValue('심장 수술 병력이 있어요');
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
