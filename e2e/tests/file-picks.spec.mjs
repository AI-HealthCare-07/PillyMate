import { expect, main, openHome, seed, test } from './helpers.mjs';

const GALAXY = 'Mozilla/5.0 (Linux; Android 14; SM-S921N) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/27.0 Chrome/125.0.0.0 Mobile Safari/537.36';
const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1';

/** 처방 올리기에서 '앨범/파일'을 눌러 파일 선택을 열어요. */
async function openPicker(page) {
  await openHome(page, await seed());
  await page.getByRole('navigation', { name: '주요 메뉴' }).getByRole('button', { name: '처방 올리기' }).click();
  const chooser = page.waitForEvent('filechooser');
  await main(page).getByRole('button', { name: '앨범/파일', exact: true }).click();
  return chooser;
}
const file = (name, mimeType) => ({ name, mimeType, buffer: Buffer.from('e2e') });

test.describe('갤럭시', () => {
  test.use({ userAgent: GALAXY, viewport: { width: 360, height: 780 } });
  test('앨범/파일은 카메라가 끼지 않게 사진 종류를 적지 않고, 사진과 PDF만 받는다', async ({ page }) => {
    const chooser = await openPicker(page);
    expect(await chooser.element().getAttribute('accept')).toBe('application/pdf,application/octet-stream');
    await chooser.setFiles(file('메모.txt', 'text/plain'));
    await expect(main(page).getByText('JPG, PNG 사진이나 PDF만 올릴 수 있어요.')).toBeVisible();
    await chooser.setFiles(file('처방전.png', 'image/png'));
    await expect(main(page).getByText('처방전.png')).toBeVisible();
    await chooser.setFiles(file('처방전.pdf', 'application/pdf'));
    await expect(main(page).getByText('처방전.pdf')).toBeVisible();
  });
});

test.describe('아이폰', () => {
  test.use({ userAgent: IPHONE, viewport: { width: 390, height: 844 } });
  test('앨범/파일은 사진과 PDF를 함께 연다', async ({ page }) => {
    const chooser = await openPicker(page);
    expect(await chooser.element().getAttribute('accept')).toBe('image/jpeg,image/png,application/pdf');
  });
});
