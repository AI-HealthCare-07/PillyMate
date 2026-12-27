import { test, expect, seed, openHome } from './helpers.mjs';

const reason = 'QTc 연장 (Torsade de Pointes)';
const condition = '조건 원문 (시간·용량 조건)';
const fixtures = {
  a: { source: 'prescription', prescription_id: 1, medication_id: 1, name: '테스트 처방 약' },
  b: { source: 'home', home_medication_id: 1, name: '테스트 집 약' },
  ingredients: ['테스트 성분'],
};

for (const kind of ['dur_taboo', 'same_ingredient']) {
  test(`함께 먹는 약 확인: ${kind} 안내는 종류에 맞게 표시된다`, async ({ page }) => {
    const s = await seed();
    await page.route('**/api/v1/children/*/medication-interactions*', (route) =>
      route.fulfill({ json: {
        interactions: [{ ...fixtures, kind, reason: kind === 'dur_taboo' ? reason : null,
          condition: kind === 'dur_taboo' ? condition : null }],
        unchecked: [], dur_checked: true, checked_count: 2,
      } }));
    await openHome(page, s);
    const dialog = page.getByRole('dialog', { name: '함께 먹는 약 확인' });
    const button = page.getByRole('button', { name: /함께 먹는 약 확인/ });
    await expect(button).toBeVisible();
    await expect(async () => {
      if (!(await dialog.isVisible())) await button.click({ timeout: 1_000 });
      await expect(dialog).toBeVisible({ timeout: 1_000 });
    }).toPass({ timeout: 8_000 });

    if (kind === 'dur_taboo') {
      await expect(dialog.getByText(/조건이 있는 병용금기/)).toBeVisible();
      await expect(dialog.getByText(`식약처 금기 사유: ${reason}`)).toBeVisible();
      await expect(dialog.getByText(`조건: ${condition}.`, { exact: false })).toBeVisible();
      await expect(dialog.getByText(/다음 사용 전에 처방한 의료기관이나 약사/)).toBeVisible();
      await expect(dialog.getByText(/응급처치를 늦추지 마세요/)).toBeVisible();
    } else {
      await expect(dialog.getByText('같은 성분이 들어 있어요')).toBeVisible();
      await expect(dialog.getByText(/응급처치를 늦추지 마세요/)).toHaveCount(0);
    }
  });
}
