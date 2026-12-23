import { confirmPrescription, expect, loginOnScreen, main, makeGuide, savedGiven, seed, slots, slotTab, stored, switchChild, test, uploadPrescription } from './helpers.mjs';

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
  await expect.poll(morning).toBe(1); // 지금은 두 약 중 부스코판만 정기 일정에 들어가요(아래 24번 처방 참고)
  expect(await savedGiven(s.prescriptions[0], '아침')).toBe(false);
  await page.reload();
  await slotTab(page, '아침').click();
  await expect(cancel).toBeVisible();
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

  test('[예상 실패: 정책 미결정] 고치지 않아도 필요시로 등록', async ({ page }) => {
    // 지금은 정기 하루 3회로 등록돼요. "값은 그대로 두고 보호자에게 묻는다"는 팀 정책과 이어진 문제라 정책을 정할 때까지 실패가 정상이에요.
    // Playwright는 예상한 실패도 passed로 세요. 이 줄은 해결된 기능이 아니에요.
    const s = await seed();
    await loginOnScreen(page, s);
    await uploadPrescription(page, '가온');
    const { body } = await confirmPrescription(page);
    const registered = med(body.medications);
    // 마지막 비교만 실패를 예상해요. 위에서 로그인·업로드·등록이 깨지면 빨간불이 나야 해요.
    // 정책을 바꿔 통과하기 시작해도 빨간불로 알려 줘요. 그때 아래 줄과 제목의 표시를 지워요.
    test.fail(true, 'OCR 필요시 판별 정책 결정 전');
    expect(registered).toEqual(PRN);
  });

  async function expectNoRegularSchedule(page) {
    await page.goto('/home');
    await page.reload();
    await expect(page.getByRole('region', { name: '필요할 때 먹는 약' })).toContainText(PRN_MED);
    await expect(slots(page)).toContainText('뮤코펙트시럽');
    await expect(slots(page)).not.toContainText(PRN_MED);
  }
});
