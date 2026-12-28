import { addDays, api, expect, main, openHome, seed, test } from './helpers.mjs';

const NAME = '가상비타민';
const KNOWN = '타이레놀정500밀리그람(아세트아미노펜)'; // 성분을 아는 약은 안내가 없어 창이 더 짧아요
const START = '사용하기 시작한 날';
const END = '마지막으로 쓰는 날';
const korean = (day) => `${Number(day.slice(5, 7))}월 ${Number(day.slice(8))}일`;

/** 사흘 전부터 쓰는 집 약을 하나 두고 홈을 열어요. */
async function openWithMedication(page, name = NAME) {
  const s = await seed();
  const path = `/children/${s.children['가온']}/home-medications`;
  const body = JSON.stringify({ name, started_on: addDays(s.today, -3) });
  expect((await api(path, s.owner, { method: 'POST', body })).ok).toBe(true);
  await openHome(page, s);
  const sent = [];
  page.on('request', (r) => r.method() === 'PATCH' && r.url().includes('/home-medications/') && sent.push(r.postDataJSON()));
  const chip = main(page).getByRole('region', { name: /집에서 함께 쓰는 약/ }).getByRole('button', { name: new RegExp(`^${name.split('(')[0]}`) });
  const dialog = page.getByRole('dialog', { name });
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

test('집 약: 시작한 날보다 이른 날은 저장할 수 없고, 지난 날은 한 번 더 물은 뒤 저장해 홈에서 빠진다', async ({ page }) => {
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
  await expect(dialog).toContainText(`${korean(yesterday)}까지만 쓴 약으로 저장할까요?`);
  await expect(dialog).toContainText('알레르기와 함께 쓰는 약을 확인할 때도 빠져요');

  // 돌아가면 고른 날짜가 그대로 있고, 아직 아무것도 저장하지 않았어요.
  await dialog.getByRole('button', { name: '날짜 다시 고르기' }).click();
  await expect(end).toHaveValue(yesterday);
  await expect(end).toBeFocused();
  await expect(dialog.getByLabel(START, { exact: true })).toHaveValue(yesterday);
  expect(sent).toEqual([]);

  await save();
  await dialog.getByRole('button', { name: '이대로 저장' }).click();
  await expect(chip).toHaveCount(0);
  expect(sent).toEqual([{ started_on: yesterday, ended_on: yesterday }]);
  expect(await saved()).toMatchObject({ started_on: yesterday, ended_on: yesterday, active: false });
});

test('집 약: 종료일을 키보드로 한 글자씩 쳐도 끝까지 들어간다', async ({ page }) => {
  const { chip, dialog, end } = await openWithMedication(page);
  await chip.click();
  // 치는 도중 날짜가 채워져 "비우기"가 생겨요. 그때도 입력 칸이 그대로 남아 있어야 해요.
  // 날짜 칸의 연, 월, 일 순서는 브라우저 언어마다 달라서, 어떤 순서로 쳐도 같은 날이 되는 숫자를 써요.
  await end.pressSequentially('12121212');
  await expect(dialog.getByRole('button', { name: `${END} 비우기` })).toBeVisible();
  await expect(end).toHaveValue('1212-12-12');
  await expect(end).toBeFocused();
});

for (const width of [390, 768, 1280]) {
  test(`집 약: 지난 날을 고르고 저장을 더블클릭해도 확인 없이 저장되지 않는다: ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const { s, sent, chip, dialog, end, saved } = await openWithMedication(page, KNOWN);
    const yesterday = addDays(s.today, -1);
    await chip.click();
    await end.fill(yesterday);
    await dialog.getByRole('button', { name: '저장', exact: true }).dblclick();
    await expect(dialog).toContainText(`${korean(yesterday)}까지만 쓴 약으로 저장할까요?`);
    expect(sent).toEqual([]);

    await dialog.getByRole('button', { name: '이대로 저장' }).click();
    await expect(chip).toHaveCount(0);
    expect(sent).toEqual([{ ended_on: yesterday }]);
    expect(await saved()).toMatchObject({ ended_on: yesterday, active: false });
  });
}

for (const width of [320, 390]) {
  test(`집 약: 좁은 화면에서도 종료일 칸, 비우기, 확인 버튼이 창 안에 들어온다: ${width}px`, async ({ page }, info) => {
    await page.setViewportSize({ width, height: 844 });
    const { s, chip, dialog, end } = await openWithMedication(page);
    await chip.click();
    await end.fill(addDays(s.today, 5));
    const clear = dialog.getByRole('button', { name: `${END} 비우기` });
    const [box, button] = [await dialog.boundingBox(), await clear.boundingBox()];
    expect(button.x + button.width).toBeLessThanOrEqual(box.x + box.width);
    expect(button.height).toBeGreaterThanOrEqual(44);
    await page.screenshot({ path: info.outputPath('dialog.png') });

    // 지난 날을 고르면 나오는 확인 버튼 두 개도 한 줄에 들어와요.
    await end.fill(addDays(s.today, -1));
    await dialog.getByRole('button', { name: '저장', exact: true }).click();
    const back = await dialog.getByRole('button', { name: '날짜 다시 고르기' }).boundingBox();
    const go = await dialog.getByRole('button', { name: '이대로 저장' }).boundingBox();
    expect(back.y).toBe(go.y);
    expect([back.height, go.height]).toEqual([48, 48]);
    await page.screenshot({ path: info.outputPath('confirm.png') });
  });
}
