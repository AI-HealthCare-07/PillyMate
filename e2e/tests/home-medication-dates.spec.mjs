import { addDays, api, expect, main, openHome, seed, test } from './helpers.mjs';

const NAME = '가상비타민';
const START = '사용하기 시작한 날';
const END = '마지막으로 쓰는 날';
const korean = (day) => `${Number(day.slice(5, 7))}월 ${Number(day.slice(8))}일`;

/** 사흘 전부터 쓰는 집 약을 하나 두고 홈을 열어요. */
async function openWithMedication(page) {
  const s = await seed();
  const path = `/children/${s.children['가온']}/home-medications`;
  const body = JSON.stringify({ name: NAME, started_on: addDays(s.today, -3) });
  expect((await api(path, s.owner, { method: 'POST', body })).ok).toBe(true);
  await openHome(page, s);
  const sent = [];
  page.on('request', (r) => r.method() === 'PATCH' && r.url().includes('/home-medications/') && sent.push(r.postDataJSON()));
  const chip = main(page).getByRole('region', { name: /집에서 함께 쓰는 약/ }).getByRole('button', { name: new RegExp(`^${NAME}`) });
  const dialog = page.getByRole('dialog', { name: NAME });
  return {
    s, sent, chip, dialog,
    end: dialog.getByLabel(END, { exact: true }),
    save: () => dialog.getByRole('button', { name: '저장', exact: true }).click(),
    saved: async () => (await (await api(path, s.owner)).json())[0],
  };
}

test('집 약: 앞으로 끝낼 날을 고르면 그날까지 쓰는 약으로 남고, 비우면 계속 쓰는 약이 된다', async ({ page }) => {
  const { s, sent, chip, dialog, end, save, saved } = await openWithMedication(page);
  const last = addDays(s.today, 5);

  await chip.click();
  await expect(end).toHaveValue('');
  await expect(dialog).toContainText('비워 두면 계속 쓰는 약으로 남아요.');
  await end.fill(last);
  await expect(dialog).toContainText('이날이 지나면 홈에서 빠져요.');
  await save();
  await expect(dialog).toHaveCount(0);
  expect(sent).toEqual([{ ended_on: last }]); // 고치지 않은 시작일은 보내지 않아요.
  expect(await saved()).toMatchObject({ ended_on: last, active: true });

  await page.goto('/history');
  await expect(main(page)).toContainText(new RegExp(`${korean(addDays(s.today, -3))}부터 .+ 중, (\\d+년 )?${korean(last)}까지`));

  await page.goto('/home');
  await chip.click();
  await expect(end).toHaveValue(last);
  await dialog.getByRole('button', { name: `${END} 비우기` }).click();
  await save();
  await expect(dialog).toHaveCount(0);
  expect(sent.at(-1)).toEqual({ ended_on: null });
  expect(await saved()).toMatchObject({ ended_on: null, active: true });
});

test('집 약: 시작한 날보다 이른 날은 저장할 수 없고, 지난 날로 저장하면 홈에서 빠진다', async ({ page }) => {
  const { s, sent, chip, dialog, end, save, saved } = await openWithMedication(page);
  const yesterday = addDays(s.today, -1);

  await chip.click();
  await end.fill(addDays(s.today, -4));
  await expect(dialog).toContainText('시작한 날과 같거나 그 뒤 날짜를 골라 주세요.');
  await expect(dialog.getByRole('button', { name: '저장', exact: true })).toBeDisabled();

  await end.fill(yesterday);
  await expect(dialog).toContainText('저장하면 홈에서 빠지고');
  await dialog.getByLabel(START, { exact: true }).fill(yesterday);
  await save();
  await expect(chip).toHaveCount(0);
  expect(sent).toEqual([{ started_on: yesterday, ended_on: yesterday }]);
  expect(await saved()).toMatchObject({ started_on: yesterday, ended_on: yesterday, active: false });
});

test('집 약: 종료일을 키보드로 한 글자씩 쳐도 끝까지 들어간다', async ({ page }) => {
  const { s, chip, dialog, end } = await openWithMedication(page);
  const year = Number(s.today.slice(0, 4)) + 1;
  await chip.click();
  // 일의 첫 숫자에서 날짜가 채워져 "비우기"가 생겨요. 그때도 입력 칸이 그대로 남아 있어야 해요.
  await end.pressSequentially(`${year}0112`);
  await expect(dialog.getByRole('button', { name: `${END} 비우기` })).toBeVisible();
  await expect(end).toHaveValue(`${year}-01-12`);
  await expect(end).toBeFocused();
});

for (const width of [320, 390]) {
  test(`집 약: 좁은 화면에서도 종료일 칸과 비우기가 창 안에 들어온다: ${width}px`, async ({ page }, info) => {
    await page.setViewportSize({ width, height: 844 });
    const { s, chip, dialog, end } = await openWithMedication(page);
    await chip.click();
    await end.fill(addDays(s.today, 5));
    const clear = dialog.getByRole('button', { name: `${END} 비우기` });
    const [box, button] = [await dialog.boundingBox(), await clear.boundingBox()];
    expect(button.x + button.width).toBeLessThanOrEqual(box.x + box.width);
    expect(button.height).toBeGreaterThanOrEqual(44);
    await page.screenshot({ path: info.outputPath('dialog.png') });
  });
}
