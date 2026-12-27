import { readFile } from 'node:fs/promises';
import { api, expect, openHome, seed, test } from './helpers.mjs';

const GALAXY = 'Mozilla/5.0 (Linux; Android 14; SM-S921N) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/27.0 Chrome/125.0.0.0 Mobile Safari/537.36';
const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1';
const SIGN = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==';

/** 투약의뢰서를 보낸 뒤 그 문서의 '출력용(A4)'을 열어요. */
async function openRequest(page) {
  const s = await seed();
  const response = await api(`/children/${s.children['가온']}/medication-requests`, s.owner, {
    method: 'POST',
    body: JSON.stringify({
      request_date: s.today, daycare_name: '가상어린이집', symptom: '콧물', guardian_name: '가상보호자', guardian_phone: '010-0000-0000', guardian_signature: SIGN,
      items: s.prescriptions[0].medication_ids.map((id) => ({ medication_id: id, slot: '점심', request_time: '13:00' })),
    }),
  });
  expect(response.ok, await response.clone().text()).toBe(true);
  await openHome(page, s);
  await page.goto(`/medication-request/result?id=${(await response.json()).request_id}`);
  await page.getByRole('tab', { name: '출력용(A4)' }).click();
  return `투약의뢰서_가온_${s.today}.pdf`;
}
const saveButton = (page) => page.getByRole('button', { name: 'PDF 저장', exact: true });

test.describe('갤럭시', () => {
  test.use({ userAgent: GALAXY, viewport: { width: 360, height: 780 } });
  test('투약의뢰서를 PDF 파일로 내려받는다', async ({ page }) => {
    const name = await openRequest(page);
    const download = page.waitForEvent('download');
    await saveButton(page).click();
    const file = await download;
    expect(file.suggestedFilename()).toBe(name);
    const pdf = await readFile(await file.path());
    expect(pdf.subarray(0, 8).toString()).toBe('%PDF-1.4');
    expect(pdf.length).toBeGreaterThan(50_000); // 빈 종이가 아닌지
    await expect(page.getByText(/'다운로드' 폴더를 확인해 주세요/)).toBeVisible();
  });
});

test.describe('아이폰', () => {
  test.use({ userAgent: IPHONE, viewport: { width: 390, height: 844 } });
  test('공유 창이 막히면 한 번 더 누를 때 만든 PDF를 그대로 보낸다', async ({ page }) => {
    await page.addInitScript(() => {
      window.sharedFiles = [];
      navigator.canShare = () => true;
      navigator.share = async ({ files }) => {
        window.sharedFiles.push(files[0]);
        if (window.sharedFiles.length === 1) throw new DOMException('시간이 지남', 'NotAllowedError');
      };
    });
    const name = await openRequest(page);
    await saveButton(page).click();
    await expect(page.getByText(/한 번 더 눌러 주세요/)).toBeVisible({ timeout: 20_000 });
    await saveButton(page).click();
    await expect.poll(() => page.evaluate(() => window.sharedFiles.length)).toBe(2);
    expect(await page.evaluate(() => [window.sharedFiles[0] === window.sharedFiles[1], window.sharedFiles[1].name, window.sharedFiles[1].type])).toEqual([true, name, 'application/pdf']);
  });
});

test('PC는 지금처럼 인쇄 창을 연다', async ({ page }) => {
  await page.addInitScript(() => { window.printed = 0; window.print = () => { window.printed += 1; }; });
  await openRequest(page);
  await page.getByRole('button', { name: 'PDF 저장과 인쇄' }).click();
  expect(await page.evaluate(() => window.printed)).toBe(1);
});
