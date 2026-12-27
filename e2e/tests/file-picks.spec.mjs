import { expect, main, openHome, seed, test } from './helpers.mjs';

const GALAXY = 'Mozilla/5.0 (Linux; Android 14; SM-S921N) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/27.0 Chrome/125.0.0.0 Mobile Safari/537.36';
const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1';

/** 버튼을 눌렀을 때 열린 파일 선택이 받는 종류 */
async function acceptOf(page, name) {
  const chooser = page.waitForEvent('filechooser');
  await main(page).getByRole('button', { name, exact: true }).click();
  return (await chooser).element().getAttribute('accept');
}

async function openUpload(page) {
  await openHome(page, await seed());
  await page.getByRole('navigation', { name: '주요 메뉴' }).getByRole('button', { name: '처방 올리기' }).click();
}

test.describe('갤럭시', () => {
  test.use({ userAgent: GALAXY, viewport: { width: 360, height: 780 } });
  test('앨범은 사진만, PDF는 PDF만 연다', async ({ page }) => {
    await openUpload(page);
    expect(await acceptOf(page, '앨범')).toBe('image/jpeg,image/png');
    expect(await acceptOf(page, 'PDF')).toBe('application/pdf');
    expect(await acceptOf(page, '앨범')).toBe('image/jpeg,image/png');
    await expect(main(page).getByRole('button', { name: '앨범/파일' })).toHaveCount(0);
  });

  test('PDF를 누른 뒤 태블릿을 가로로 돌려도 파일 업로드는 사진과 PDF를 함께 연다', async ({ page }) => {
    await openUpload(page);
    expect(await acceptOf(page, 'PDF')).toBe('application/pdf');
    await page.setViewportSize({ width: 1280, height: 800 });
    expect(await acceptOf(page, '파일 업로드')).toBe('image/jpeg,image/png,application/pdf');
  });
});

test.describe('아이폰', () => {
  test.use({ userAgent: IPHONE, viewport: { width: 390, height: 844 } });
  test('앨범/파일 버튼 하나로 사진과 PDF를 함께 연다', async ({ page }) => {
    await openUpload(page);
    expect(await acceptOf(page, '앨범/파일')).toBe('image/jpeg,image/png,application/pdf');
  });
});
