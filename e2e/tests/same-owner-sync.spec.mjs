import { api, confirmPrescription, expect, main, makeGuide, openHome, seed, slotTab, test, uploadPrescription } from './helpers.mjs';

test('같은 주보호자 계정에서 저장한 알림 시각과 켜짐 설정도 다른 기기의 변경을 따른다', async ({ page }) => {
  const s = await seed();
  const [rx] = s.prescriptions;
  await openHome(page, s);
  await page.goto('/my/alarms');
  const toggle = page.getByRole('switch', { name: /^가온 · .*복약 알림$/ });
  await expect(toggle).toBeChecked();
  await page.getByRole('button', { name: /^가온 · .*알림 시간 설정$/ }).click();
  const dialog = page.getByRole('dialog', { name: '알림 시간 설정' });
  await dialog.getByLabel('아침').fill('08:20');
  await dialog.getByRole('button', { name: '저장하기' }).click();
  await expect(dialog).toHaveCount(0);
  await expect(main(page)).toContainText('08:20');
  const saved = page.waitForResponse((r) => r.request().method() === 'PATCH' && r.url().endsWith('/alarms'));
  await toggle.click();
  expect((await saved).ok()).toBe(true);
  await expect(toggle).not.toBeChecked();

  // 동일 계정의 다른 기기가 서버에 저장했다고 가정한다. 기존 탭을 새로고침하지 않는다.
  expect((await api(`/prescriptions/${rx.id}/alarms`, s.owner, {
    method: 'PATCH', body: JSON.stringify({ enabled: true, times: { 아침: '09:05' } }),
  })).ok).toBe(true);
  await expect(toggle).toBeChecked({ timeout: 15_000 });
  await expect(main(page)).toContainText('09:05');
  await expect(main(page)).not.toContainText('08:20');
});

test('이 탭에서 등록하고 가이드를 만든 처방도 같은 계정의 다른 기기에서 지우면 사라진다', async ({ page }) => {
  const s = await seed();
  await openHome(page, s);
  await uploadPrescription(page, '가온');
  await page.getByRole('radio', { name: '정해진 대로 써요' }).click();
  const { id } = await confirmPrescription(page);
  await makeGuide(page);
  await expect(page.locator('[data-app-hero]')).toContainText('한결산부인과의원');
  // 페이지 이동 없이도 가이드가 사라지고 목록으로 돌아와야 한다.
  expect((await api(`/prescriptions/${id}`, s.owner, { method: 'DELETE' })).status).toBe(204);
  await expect(page).toHaveURL(/\/history\?tab=guides$/, { timeout: 15_000 });
  await expect(main(page)).not.toContainText('한결산부인과의원');
  await page.getByRole('navigation', { name: '주요 메뉴' }).getByRole('button', { name: '홈' }).click();
  await slotTab(page, '아침').click();
  await expect(main(page)).not.toContainText('한결산부인과의원');
});
