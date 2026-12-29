import { answerPrn, api, collectErrors, confirmPrescription, expect, giveOnHome, loginOnScreen, main, makeGuide, onSave, openHome, openLoginForm, sameIngredient, savedCount, seed, slotTab, switchChild, test, uploadPrescription } from './helpers.mjs';
import { makeInvite, makeRequest } from './screens.mjs';

const CHECKING = '알림의 아이를 확인하고 있어요.';
const CHILDREN = '**/api/v1/children';
const showing = (page, name) => expect(page.getByRole('button', { name: `아이 바꾸기, 지금은 ${name}` })).toBeVisible({ timeout: 15_000 });
const bellCount = (page, count) => expect(page.getByRole('button', { name: `알림 ${count}개`, exact: true })).toBeVisible();

test.beforeEach(({ context }) => context.grantPermissions(['notifications']));

/** 실제 서비스 워커. 브라우저는 진짜 클릭 때만 창을 앞으로 가져오게 해서, 그 부분만 성공한 것으로 바꿔요. */
async function worker(page) {
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => {}));
  const context = page.context();
  const sw = context.serviceWorkers()[0] ?? (await context.waitForEvent('serviceworker'));
  await sw.evaluate(() => {
    WindowClient.prototype.focus = async function focus() { return this; };
    if (self.shown) return;
    // 뜬 알림을 여기 적어요. getNotifications()는 맥에서 시험용 Chrome을 여러 개 같이 돌리면 다른 Chrome이 지운 알림이 빠져요.
    self.shown = [];
    const show = registration.showNotification.bind(registration);
    registration.showNotification = async (title, options) => {
      await show(title, options);
      self.shown = [...self.shown.filter((n) => n.tag !== options.tag), { ...options, title }];
    };
  });
  return sw;
}

/** 푸시 서비스가 보낸 것처럼 서비스 워커에 푸시를 넣어요. */
async function deliver(page, ...messages) {
  const cdp = await page.context().newCDPSession(page);
  const registered = new Promise((resolve) => {
    cdp.on('ServiceWorker.workerRegistrationUpdated', ({ registrations }) => registrations[0] && resolve(registrations[0].registrationId));
  });
  await cdp.send('ServiceWorker.enable');
  const registrationId = await registered;
  const origin = new URL(page.url()).origin;
  await Promise.all(messages.map((m) => cdp.send('ServiceWorker.deliverPushMessage', { origin, registrationId, data: JSON.stringify(m) })));
}
const shown = (sw) => sw.evaluate(() => self.shown
  .map((n) => ({ tag: n.tag, title: n.title, body: n.body, childId: n.data?.childId ?? null })).sort((a, b) => a.tag.localeCompare(b.tag)));
const dose = (childId, more = {}) => ({ title: 'PillyMate 복약 알림', body: '내용', tag: `dose-${childId}-1852`, child_id: childId, ...more });

/** 그 아이의 푸시가 와서 누른 것. 누른 시각은 화면 시계와 맞춰요. */
async function tapPush(page, childId, message = dose(childId)) {
  const sw = await worker(page);
  await deliver(page, message);
  const { tag } = message;
  await expect.poll(async () => (await shown(sw)).some((n) => n.tag === tag)).toBe(true);
  const at = await page.evaluate(() => Date.now());
  await sw.evaluate(async ([tag, at]) => {
    Date.now = () => at;
    await openFromNotification({ close() {}, data: self.shown.find((n) => n.tag === tag).data });
  }, [tag, at]);
}
/** 열린 창이 없을 때 눌러 새 창이 열리기 직전 상태 */
async function leaveForNewWindow(page, childId) {
  const sw = await worker(page);
  const at = await page.evaluate(() => Date.now());
  await sw.evaluate((target) => savePushTarget(target), { childId: String(childId), at });
}

test.describe('푸시가 왔을 때', () => {
  test('두 아이의 푸시가 같은 순간에 와도 알림이 각각 남고 아이 번호가 맞다', async ({ page }) => {
    await page.goto('/login');
    const sw = await worker(page);
    await deliver(page, dose(11), dose(12));
    await expect.poll(async () => (await shown(sw)).map((n) => [n.tag, n.childId])).toEqual([['dose-11-1852', '11'], ['dose-12-1852', '12']]);
  });

  test('아이 번호가 없거나 잘못된 푸시도 뜨고, 번호는 넣지 않는다', async ({ page }) => {
    await page.goto('/login');
    const sw = await worker(page);
    const bad = [undefined, '../x', 0, -1, 1.5, true];
    await deliver(page, ...bad.map((child_id, i) => ({ title: 'PillyMate', body: '내용', tag: `dose-${i}`, child_id })));
    await expect.poll(async () => (await shown(sw)).map((n) => n.childId)).toEqual(bad.map(() => null));
  });

  test('기본은 이름과 약을 모두 숨기고, 고른 설정대로 바뀐다', async ({ page }) => {
    await page.goto('/login');
    const sw = await worker(page);
    const message = dose(11, { body: '💊 가온 저녁 약 먹일 시간이에요 (감기시럽 5mL)', summary: '💊 가온 저녁 약 먹일 시간이에요' });
    const hidden = '💊 약 챙길 시간이에요';
    const cases = [[null, message, hidden], ['name', message, message.summary], ['true', message, message.body], ['false', message, hidden], ['name', dose(11), hidden]];
    for (const [i, [setting, sent, body]] of cases.entries()) {
      await sw.evaluate(async (value) => {
        const cache = await caches.open('pillymate-notification-settings');
        if (value === null) await cache.delete('/notification-preview-setting');
        else await cache.put('/notification-preview-setting', new Response(value));
      }, setting);
      await deliver(page, { ...sent, tag: `dose-${i}-1852` });
      await expect.poll(async () => (await shown(sw)).find((n) => n.tag === `dose-${i}-1852`)?.body).toBe(body);
    }
  });

  test('브라우저 저장소가 답하지 않아도 이름을 숨긴 알림이 뜨고, 누르면 앱이 열린다', async ({ page }) => {
    await page.goto('/login');
    const sw = await worker(page);
    await sw.evaluate(() => { caches.open = () => new Promise(() => {}); });
    await deliver(page, dose(11, { body: '가온 콧물약', summary: '가온의 약 챙길 시간이에요' }));
    await expect.poll(async () => (await shown(sw)).map((n) => n.body)).toEqual(['💊 약 챙길 시간이에요']);
    const opened = await sw.evaluate(async () => {
      const urls = [];
      self.clients.matchAll = async () => []; // 열린 창이 없어요
      self.clients.openWindow = async (url) => { urls.push(url); };
      await Promise.race([openFromNotification({ close() {}, data: { childId: '11' } }), new Promise((resolve) => setTimeout(resolve, 6000))]);
      return urls;
    });
    expect(opened).toEqual(['/']);
  });

  for (const slow of ['open', 'put']) {
    test(`저장소가 앱을 연 뒤에야 답하면(${slow}) 아이 번호를 남기지 않는다`, async ({ page }) => {
      await page.goto('/login');
      const sw = await worker(page);
      const result = await sw.evaluate(async (slow) => {
        self.clients.matchAll = async () => []; // 열린 창이 없어요
        let opened = false;
        self.clients.openWindow = async () => { opened = true; };
        const target = slow === 'open' ? CacheStorage.prototype : Cache.prototype;
        const real = target[slow];
        let answered;
        const done = new Promise((resolve) => { answered = resolve; });
        target[slow] = async function late(...args) {
          await new Promise((resolve) => setTimeout(resolve, 4000));
          const value = await real.apply(this, args);
          answered();
          return value;
        };
        await openFromNotification({ close() {}, data: { childId: '11' } });
        const openedFirst = opened;
        await done;
        target[slow] = real;
        await new Promise((resolve) => setTimeout(resolve, 500));
        return { openedFirst, left: Boolean(await (await caches.open('pillymate-push-target')).match('/push-target')) };
      }, slow);
      expect(result).toEqual({ openedFirst: true, left: false });
    });
  }

  test('보고 있는 창을 먼저 고르고, 로그인 없이 여는 화면은 고르지 않는다', async ({ page }) => {
    await page.goto('/login');
    const sw = await worker(page);
    const picked = await sw.evaluate(() => {
      const w = (path, more = {}) => ({ url: `${self.location.origin}${path}`, focused: false, visibilityState: 'hidden', ...more });
      const [first, seen, focused] = [w('/home'), w('/my', { visibilityState: 'visible' }), w('/history', { focused: true })];
      return [
        ...['/share/medication-request', '/share/temporary', '/child-consent', '/invite'].map((path) => pickWindow([w(path, { focused: true })])),
        pickWindow([first, seen, focused]) === focused, pickWindow([first, seen]) === seen, pickWindow([first]) === first, pickWindow([]),
      ];
    });
    expect(picked).toEqual([null, null, null, null, true, true, true, null]);
  });
});

test.describe('푸시를 눌렀을 때', () => {
  test('나래를 보다가 가온의 푸시를 누르면 가온의 홈이 열린다', async ({ page }) => {
    const s = await seed();
    await openHome(page, s);
    await switchChild(page, '나래');
    await page.goto('/history');
    await showing(page, '나래');
    await tapPush(page, s.children.가온);
    await expect(page).toHaveURL(/\/home$/);
    await showing(page, '가온');
    await slotTab(page, '아침').click();
    await expect(main(page)).toContainText('뮤코펙트시럽');
    await expect(main(page)).not.toContainText('나래전용시럽');
    await expect(page.getByText(CHECKING)).toHaveCount(0);
  });

  test('투약확인서 푸시는 약 이름 없이 뜨고, 누르면 그 아이의 어린이집 기록이 열린다', async ({ page }) => {
    const s = await seed();
    await makeRequest(s);
    await openHome(page, s);
    await switchChild(page, '나래');
    const message = { title: 'PillyMate 투약확인서', body: '📋 가온 투약확인서가 도착했어요', summary: '📋 가온 투약확인서가 도착했어요', tag: 'request-1', child_id: s.children.가온, view: 'daycare' };
    await tapPush(page, s.children.가온, message);
    expect((await shown(await worker(page))).find((n) => n.tag === 'request-1').body).toBe('📋 투약확인서가 도착했어요'); // 기본은 이름 숨김
    await showing(page, '가온');
    await expect(page).toHaveURL(/\/history\?tab=daycare$/);
    await expect(main(page)).toContainText('가상어린이집');
  });

  test('다른 아이의 가이드를 보다가 눌러도 가이드 목록이 아니라 그 아이의 홈이 열린다', async ({ page }) => {
    const s = await seed();
    await openHome(page, s);
    await uploadPrescription(page, '가온');
    await answerPrn(page);
    await confirmPrescription(page);
    await makeGuide(page);
    await tapPush(page, s.children.나래);
    await showing(page, '나래');
    await expect(page).toHaveURL(/\/home$/);
  });

  test('처방을 확인하다가 눌러도 묻지 않고, 뒤로 가도 그 아이의 화면이다', async ({ page }) => {
    const s = await seed();
    await openHome(page, s);
    await uploadPrescription(page, '가온');
    await answerPrn(page);
    await tapPush(page, s.children.나래);
    await showing(page, '나래');
    await expect(page).toHaveURL(/\/home$/);
    await expect(page.getByRole('alertdialog')).toHaveCount(0);
    await page.goBack();
    await expect(page).not.toHaveURL(/\/prescriptions\/confirm/);
    await showing(page, '나래');
  });

  test('앱이 닫혀 있어도 그 아이로 열리고, 전에 보던 아이의 약이 먼저 보이지 않는다', async ({ page }) => {
    const s = await seed();
    await openHome(page, s);
    await switchChild(page, '나래');
    await leaveForNewWindow(page, s.children.가온);
    // 확인용으로 새로 받는 두 번째 목록만 늦춰요. 첫 목록이 와서 나래의 홈이 그려진 뒤에도 덮여 있어야 해요.
    let n = 0;
    await page.route(CHILDREN, async (route) => {
      n += 1;
      if (n === 2) await new Promise((resolve) => setTimeout(resolve, 1500));
      await route.continue();
    });
    await page.goto('/');
    await expect(page.getByText(CHECKING)).toBeVisible();
    await expect.poll(() => n).toBeGreaterThanOrEqual(2);
    const cover = await page.evaluate(() => document.elementFromPoint(window.innerWidth / 2, window.innerHeight / 2).closest('.fixed')?.textContent);
    expect(cover).toBe(CHECKING);
    await page.keyboard.press('Tab');
    expect(await page.evaluate(() => document.activeElement.textContent)).toBe(CHECKING); // 덮인 버튼으로 넘어가지 않아요
    await showing(page, '가온');
    await expect(page).toHaveURL(/\/home$/);
  });

  test('로그인이 풀려 있으면 로그인한 뒤 그 아이의 홈이 열린다', async ({ page }) => {
    const s = await seed();
    await page.goto('/login');
    await tapPush(page, s.children.나래);
    await expect(page.getByText(CHECKING)).toHaveCount(0);
    await openLoginForm(page);
    await page.getByLabel('이메일').fill(s.owner.email);
    await page.getByLabel('비밀번호').fill(s.password);
    await page.getByRole('button', { name: '로그인', exact: true }).click();
    await showing(page, '나래');
    await expect(page).toHaveURL(/\/home$/);
  });

  for (const path of ['/home', '/my']) {
    test(`로그인이 만료된 채 ${path}에서 누르면 로그인 화면으로 가고, 로그인하면 그 아이의 홈이 열린다`, async ({ page }) => {
      const s = await seed();
      await loginOnScreen(page, s); // openHome은 새로고침할 때마다 다시 로그인시켜요
      await page.goto(path);
      await showing(page, '가온');
      await page.clock.install({ time: new Date() });
      await page.clock.setFixedTime(new Date(Date.now() + 13 * 3600_000));
      // 뒤에 있다가 앞으로 나온 창. 만료된 뒤 화면이 한 번 다시 그려져도 푸시를 놓치지 않아야 해요.
      await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
      await page.waitForTimeout(500);
      await tapPush(page, s.children.나래);
      await expect(page).toHaveURL(/\/login\?reason=expired$/);
      await page.clock.setFixedTime(new Date());
      await openLoginForm(page);
      await page.getByLabel('이메일').fill(s.owner.email);
      await page.getByLabel('비밀번호').fill(s.password);
      await page.getByRole('button', { name: '로그인', exact: true }).click();
      await showing(page, '나래');
      await expect(page).toHaveURL(/\/home$/);
    });
  }

  test('로그인이 만료된 화면에 적던 글이 있으면 먼저 묻는다', async ({ page }) => {
    const s = await seed();
    await loginOnScreen(page, s);
    await page.goto('/medication-request');
    const symptom = page.getByLabel(/현재 증상/);
    await symptom.fill('기침');
    await page.clock.install({ time: new Date() });
    await page.clock.setFixedTime(new Date(Date.now() + 13 * 3600_000));
    await tapPush(page, s.children.나래);
    const ask = page.getByRole('alertdialog', { name: '로그인이 만료됐어요' });
    await expect(ask).toContainText('작성 중인 투약의뢰서');
    await ask.getByRole('button', { name: '이 화면에 있기' }).click();
    await expect(ask).toHaveCount(0);
    await expect(symptom).toHaveValue('기침');
    await tapPush(page, s.children.나래);
    await ask.getByRole('button', { name: '로그인하기' }).click();
    await expect(page).toHaveURL(/\/login\?reason=expired$/);
    expect(await page.evaluate(() => sessionStorage.getItem('pillymate.pushChild'))).toContain(`"${s.children.나래}"`);
  });

  test('로그인이 만료됐으면 골라 둔 처방 사진이 있어도 먼저 묻는다', async ({ page }) => {
    const s = await seed();
    await loginOnScreen(page, s);
    await page.getByRole('navigation', { name: '주요 메뉴' }).getByRole('button', { name: '처방 올리기' }).click();
    await page.locator('input[type=file]').last().setInputFiles(new URL('../fixtures/mock_photo.png', import.meta.url).pathname);
    await expect(page.getByAltText(/선택한 .* 미리보기/).filter({ visible: true }).first()).toBeVisible();
    await page.clock.install({ time: new Date() });
    await page.clock.setFixedTime(new Date(Date.now() + 13 * 3600_000));
    await tapPush(page, s.children.나래);
    await expect(page.getByRole('alertdialog', { name: '로그인이 만료됐어요' })).toContainText('처방 올리기에 고른 사진');
    await page.goBack(); // 만료돼서 로그인 화면이 열려요. 그 위에 창이 남지 않아야 해요.
    await expect(page).toHaveURL(/\/login/);
    await expect(page.getByRole('alertdialog')).toHaveCount(0);
  });

  test('로그인한 뒤 브라우저 저장소가 답하지 않아도 그 아이의 홈이 열린다', async ({ page }) => {
    const s = await seed();
    await page.goto('/login');
    await tapPush(page, s.children.나래);
    await page.addInitScript(() => { caches.open = () => new Promise(() => {}); });
    await page.reload();
    await openLoginForm(page);
    await page.getByLabel('이메일').fill(s.owner.email);
    await page.getByLabel('비밀번호').fill(s.password);
    await page.getByRole('button', { name: '로그인', exact: true }).click();
    await showing(page, '나래');
    await expect(page.getByText(CHECKING)).toHaveCount(0);
  });

  test('공유가 해제된 아이의 푸시는 안내를 띄우고 그 아이를 보이지 않는다', async ({ page }) => {
    const s = await seed();
    await openHome(page, s, s.helper);
    expect((await api(`/caregivers/${s.helper.id}`, s.owner, { method: 'DELETE' })).ok).toBe(true);
    await tapPush(page, s.children.가온);
    const notice = page.getByRole('alertdialog', { name: '이 알림의 아이를 볼 수 없어요' });
    await expect(notice).toContainText('공유가 해제된 아이일 수 있어요.');
    await expect(notice).not.toContainText('다른 아이의 정보예요');
    await notice.getByRole('button', { name: '확인' }).click();
    await expect(notice).toHaveCount(0);
    await expect(main(page)).not.toContainText('뮤코펙트시럽');
  });

  test('목록을 못 받으면 옮기지 않고, 다시 시도하면 열린다', async ({ page }) => {
    const s = await seed();
    await openHome(page, s);
    await switchChild(page, '나래');
    await page.route(CHILDREN, (route) => route.abort());
    await tapPush(page, s.children.가온);
    const notice = page.getByRole('alertdialog', { name: '알림의 아이를 불러오지 못했어요' });
    await expect(notice).toBeVisible();
    await showing(page, '나래');
    await page.unroute(CHILDREN);
    await notice.getByRole('button', { name: '다시 시도' }).click();
    await showing(page, '가온');
    await expect(notice).toHaveCount(0);
  });

  test('푸시로 새로 연 앱이 목록을 못 받으면, 안내를 닫은 뒤 다시 불러올 수 있다', async ({ page }) => {
    const s = await seed();
    await openHome(page, s);
    await leaveForNewWindow(page, s.children.나래);
    await page.route(CHILDREN, (route) => route.abort());
    await page.goto('/');
    await page.getByRole('alertdialog', { name: '알림의 아이를 불러오지 못했어요' }).getByRole('button', { name: '닫기' }).first().click();
    await expect(page.getByText('아이 정보를 불러오지 못했어요')).toBeVisible();
    await page.unroute(CHILDREN);
    await page.getByRole('button', { name: '다시 불러오기' }).click();
    await showing(page, '가온');
  });

  test('저장소가 느릴 때 두 알림을 연달아 누르면 먼저 누른 아이로 돌아가지 않는다', async ({ page }) => {
    const s = await seed();
    await openHome(page, s);
    await leaveForNewWindow(page, s.children.가온);
    await page.addInitScript(() => {
      const open = caches.open.bind(caches);
      const ready = new Promise((resolve) => { window.answerCaches = resolve; });
      let n = 0;
      caches.open = async (name) => {
        n += 1;
        const first = n === 1; // 앱을 열 때 번호를 꺼내는 요청. 나중에 지우는 요청보다 먼저 끝나요
        await ready;
        if (!first) await new Promise((resolve) => setTimeout(resolve, 500));
        return open(name);
      };
    });
    await page.goto('/');
    await showing(page, '가온');
    await tapPush(page, s.children.나래);
    await showing(page, '나래');
    await page.evaluate(() => window.answerCaches());
    await page.waitForTimeout(1500);
    await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange'))); // 다른 앱에 다녀왔어요
    await page.waitForTimeout(1500);
    await showing(page, '나래');
    expect(await page.evaluate(() => sessionStorage.getItem('pillymate.pushChild'))).toBeNull();
  });

  test('두 알림을 연달아 누르면 첫 응답이 늦게 와도 마지막 아이가 열린다', async ({ page }) => {
    const s = await seed();
    await openHome(page, s);
    let n = 0;
    await page.route(CHILDREN, async (route) => {
      n += 1;
      if (n === 1) await new Promise((resolve) => setTimeout(resolve, 1500));
      await route.continue();
    });
    await tapPush(page, s.children.나래);
    await tapPush(page, s.children.가온);
    await showing(page, '가온');
    await page.waitForTimeout(2000);
    await showing(page, '가온');
    await expect(page.getByText(CHECKING)).toHaveCount(0);
  });

  test('창이 두 개면 보고 있는 창 하나만 바뀐다', async ({ page, context }) => {
    const s = await seed();
    await openHome(page, s);
    const other = await context.newPage();
    collectErrors(other);
    await openHome(other, s);
    await other.bringToFront();
    await tapPush(other, s.children.나래);
    const names = async () => Promise.all([page, other].map(async (p) => (await p.getByRole('button', { name: /아이 바꾸기, 지금은/ }).getAttribute('aria-label')).split(' ').at(-1)));
    await expect.poll(async () => (await names()).sort()).toEqual(['가온', '나래']);
  });

  test('로그아웃하면 기다리던 번호가 지워진다', async ({ page }) => {
    const s = await seed();
    await loginOnScreen(page, s); // openHome은 새로고침할 때마다 다시 로그인시켜요
    await page.goto('/my');
    const logout = page.getByRole('button', { name: '로그아웃' }).last();
    await expect(logout).toBeVisible();
    await leaveForNewWindow(page, s.children.나래);
    await logout.click();
    await expect(page).toHaveURL(/\/login/);
    const sw = await worker(page);
    expect(await sw.evaluate(async () => Boolean(await (await caches.open('pillymate-push-target')).match('/push-target')))).toBe(false);
    expect(await page.evaluate(() => sessionStorage.getItem('pillymate.pushChild'))).toBeNull();
  });
});

test.describe('적던 글이 있을 때', () => {
  const openHomeMed = async (page) => {
    await page.getByRole('button', { name: '쓰는 약 더하기' }).filter({ visible: true }).first().click();
    return page.getByRole('dialog', { name: '쓰는 약 더하기' });
  };

  test('먼저 묻고, Esc를 눌러도 아래 창의 글이 남고, 계속 작성하기를 누르면 그대로다', async ({ page }) => {
    const s = await seed();
    await openHome(page, s);
    const form = await openHomeMed(page);
    await form.getByLabel('약 이름').fill('비타민');
    await tapPush(page, s.children.나래);
    const ask = page.getByRole('alertdialog', { name: '나래의 홈으로 옮길까요?' });
    await expect(ask).toContainText('적던 집 약 정보');
    await expect(ask.getByRole('button', { name: '계속 작성하기' })).toBeFocused();
    await page.keyboard.press('Escape');
    await expect(ask).toBeVisible();
    await ask.getByRole('button', { name: '계속 작성하기' }).click();
    await expect(ask).toHaveCount(0);
    await expect(form.getByLabel('약 이름')).toHaveValue('비타민');
    await tapPush(page, s.children.나래);
    await ask.getByRole('button', { name: '옮기기' }).click();
    await showing(page, '나래');
    await expect(form).toHaveCount(0);
  });

  test('취소해 닫은 창의 글로는 묻지 않는다', async ({ page }) => {
    const s = await seed();
    await openHome(page, s);
    const form = await openHomeMed(page);
    await form.getByLabel('약 이름').fill('비타민');
    await form.getByRole('button', { name: '취소' }).click();
    await expect(form).toHaveCount(0);
    await tapPush(page, s.children.나래);
    await showing(page, '나래');
    await expect(page.getByRole('alertdialog')).toHaveCount(0);
  });

  test('알림 시간 창은 바꿨을 때만 묻는다', async ({ page }) => {
    const s = await seed();
    await openHome(page, s);
    await page.goto('/my/alarms');
    await page.getByRole('button', { name: /^가온 · .*알림 시간 설정$/ }).click();
    const dialog = page.getByRole('dialog', { name: '알림 시간 설정' });
    await dialog.getByLabel('아침').fill('08:20');
    await tapPush(page, s.children.나래);
    const ask = page.getByRole('alertdialog', { name: '나래의 홈으로 옮길까요?' });
    await expect(ask).toContainText('바꾸던 알림 시간');
    await ask.getByRole('button', { name: '계속 작성하기' }).click();
    await dialog.getByLabel('아침').fill('08:00');
    await tapPush(page, s.children.나래);
    await showing(page, '나래');
    await expect(page).toHaveURL(/\/home$/);
  });

  test('바꾸던 알림 시간을 취소하면 묻지 않는다', async ({ page }) => {
    const s = await seed();
    await openHome(page, s);
    await page.goto('/my/alarms');
    await page.getByRole('button', { name: /^가온 · .*알림 시간 설정$/ }).click();
    const dialog = page.getByRole('dialog', { name: '알림 시간 설정' });
    await dialog.getByLabel('아침').fill('08:20');
    await page.keyboard.press('Escape');
    await expect(dialog).toHaveCount(0);
    await tapPush(page, s.children.나래);
    await showing(page, '나래');
    await expect(page.getByRole('alertdialog')).toHaveCount(0);
  });

  test('투약의뢰서에 적은 글은 묻고, 지우면 묻지 않는다', async ({ page }) => {
    const s = await seed();
    await openHome(page, s);
    await page.goto('/medication-request');
    const symptom = page.getByLabel(/현재 증상/);
    await symptom.fill('기침');
    await tapPush(page, s.children.나래);
    const ask = page.getByRole('alertdialog', { name: '나래의 홈으로 옮길까요?' });
    await expect(ask).toContainText('작성 중인 투약의뢰서');
    await ask.getByRole('button', { name: '계속 작성하기' }).click();
    await expect(symptom).toHaveValue('기침');
    await symptom.fill('');
    await tapPush(page, s.children.나래);
    await showing(page, '나래');
  });

  test('골라 둔 처방 사진은 옮겨도 남아서 묻지 않는다', async ({ page }) => {
    const s = await seed();
    await openHome(page, s);
    const upload = () => page.getByRole('navigation', { name: '주요 메뉴' }).getByRole('button', { name: '처방 올리기' }).click();
    await upload();
    await page.locator('input[type=file]').last().setInputFiles(new URL('../fixtures/mock_photo.png', import.meta.url).pathname);
    await expect(page.getByAltText(/선택한 .* 미리보기/).filter({ visible: true }).first()).toBeVisible();
    await tapPush(page, s.children.나래);
    await showing(page, '나래');
    await expect(page.getByRole('alertdialog')).toHaveCount(0);
    await switchChild(page, '가온');
    await upload();
    await expect(page.getByAltText(/선택한 .* 미리보기/).filter({ visible: true }).first()).toBeVisible();
  });

  test('한 번만 보이는 초대 링크와 PIN은 묻고, 초대를 취소하면 묻지 않는다', async ({ page }) => {
    const s = await seed();
    await openHome(page, s);
    // 화면 시계는 오전 9시에 멈춰 있어서, 만료 시각도 그 시계에 맞춰요.
    const ends = (minutes) => new Date(Date.parse(`${s.today}T09:00:00+09:00`) + minutes * 60_000).toISOString();
    await page.route('**/api/v1/caregivers/invites', async (route) => {
      if (route.request().method() !== 'POST') return route.continue();
      const response = await route.fetch();
      return route.fulfill({ response, json: { ...(await response.json()), expires_at: ends(60), pin_expires_at: ends(10) } });
    });
    await page.goto('/share');
    await page.getByRole('button', { name: '초대 링크 만들기' }).click();
    const sent = page.getByRole('dialog', { name: '보낸 초대' });
    const pin = await sent.getByLabel(/^인증 PIN /).textContent();
    await tapPush(page, s.children.나래);
    const ask = page.getByRole('alertdialog', { name: '나래의 홈으로 옮길까요?' });
    await expect(ask).toContainText('부보호자에게 보낼 초대 링크와 PIN');
    await ask.getByRole('button', { name: '계속 작성하기' }).click();
    await expect(sent.getByLabel(/^인증 PIN /)).toHaveText(pin);
    await sent.getByRole('button', { name: '이 초대 취소' }).click();
    await expect(sent).toHaveCount(0);
    await tapPush(page, s.children.나래);
    await showing(page, '나래');
    await expect(page).toHaveURL(/\/home$/);
  });

  test('보낸 초대의 PIN을 새로 받으면 묻고, PIN 시간이 지나면 묻지 않는다', async ({ page }) => {
    const s = await seed();
    await makeInvite(s);
    await openHome(page, s);
    await page.route('**/api/v1/caregivers/invites/*/pin', async (route) => {
      const response = await route.fetch();
      const now = await page.evaluate(() => Date.now());
      return route.fulfill({ response, json: { ...(await response.json()), pin_expires_at: new Date(now + 60_000).toISOString() } });
    });
    await page.goto('/share');
    await page.getByRole('button', { name: 'PIN 새로 받기' }).click();
    await expect(page.getByLabel(/^인증 PIN /)).toBeVisible();
    await tapPush(page, s.children.나래);
    const ask = page.getByRole('alertdialog', { name: '나래의 홈으로 옮길까요?' });
    await expect(ask).toContainText('부보호자에게 알려 줄 PIN');
    await ask.getByRole('button', { name: '계속 작성하기' }).click();
    await page.clock.fastForward(61_000);
    await expect(page.getByText('PIN 시간이 지났어요.')).toBeVisible();
    await tapPush(page, s.children.나래);
    await showing(page, '나래');
  });

  test('투약의뢰서 공유 링크는 보이는 동안 묻는다', async ({ page }) => {
    const s = await seed();
    const request = await makeRequest(s);
    await openHome(page, s);
    await page.goto(`/medication-request/result?id=${request.request_id}`);
    await page.getByRole('button', { name: '새 공유 링크 만들기' }).click();
    await page.getByRole('alertdialog').getByRole('button', { name: /만들기/ }).click();
    const link = page.getByText(/\/share\/medication-request#/);
    const url = await link.textContent();
    await tapPush(page, s.children.나래);
    const ask = page.getByRole('alertdialog', { name: '나래의 홈으로 옮길까요?' });
    await expect(ask).toContainText('선생님께 보낼 공유 링크');
    await ask.getByRole('button', { name: '계속 작성하기' }).click();
    await expect(link).toHaveText(url);
    await page.getByRole('button', { name: '공유 중단' }).click();
    await page.getByRole('alertdialog').getByRole('button', { name: '공유 멈추기' }).click();
    await expect(link).toHaveCount(0);
    await tapPush(page, s.children.나래);
    await showing(page, '나래');
  });

  test('아이 본인 동의 링크는 창이 열려 있는 동안 묻는다', async ({ page }) => {
    const s = await seed();
    // 테스트 자료의 아이는 어려서, 만 14세가 넘어 본인 동의가 필요한 아이처럼 보이게 바꿔요.
    await page.route(CHILDREN, async (route) => {
      const response = await route.fetch();
      const json = await response.json();
      for (const child of json) child.consent = { ...child.consent, child_consent_required: true, child_agreed: false };
      return route.fulfill({ response, json });
    });
    await page.route('**/api/v1/children/*/consent-links', (route) =>
      route.fulfill({ status: 201, json: { token: 'test-token', consent_url: '', expires_at: `${s.today}T23:00:00+09:00` } }));
    await openHome(page, s);
    await page.goto('/my');
    await main(page).getByRole('button', { name: /^가온/ }).first().click();
    await page.getByRole('button', { name: '아이 동의 받기' }).click();
    const link = page.getByLabel('아이 동의 링크');
    await expect(link).toHaveValue(/#test-token$/);
    await tapPush(page, s.children.나래);
    const ask = page.getByRole('alertdialog', { name: '나래의 홈으로 옮길까요?' });
    await expect(ask).toContainText('아이에게 보낼 동의 링크');
    await ask.getByRole('button', { name: '계속 작성하기' }).click();
    await expect(link).toHaveValue(/#test-token$/);
    await page.getByRole('dialog').getByRole('button', { name: '닫기' }).last().click();
    await expect(link).toHaveCount(0);
    await tapPush(page, s.children.나래);
    await showing(page, '나래');
  });
});

test.describe('같은 성분이라 다시 물을 때', () => {
  const DROPPED = '가온의 아침 약은 체크하지 않았어요.';
  const question = (page) => page.getByRole('alertdialog', { name: /그래도 체크할까요\?$/ });

  test('줄 서 있던 질문까지 닫혀 옮긴 아이의 홈에 뜨지 않고, 돌아가면 다시 체크할 수 있다', async ({ page }) => {
    const s = await seed(2);
    await openHome(page, s);
    let saves = 0;
    await onSave(page, async (route, n) => {
      await route.fulfill(sameIngredient);
      saves = n;
    });
    await giveOnHome(page, '아침');
    await expect(question(page)).toContainText('가온의 아침 약');
    await expect.poll(() => saves).toBe(2);
    await tapPush(page, s.children.나래);
    const ask = page.getByRole('alertdialog', { name: '나래의 홈으로 옮길까요?' });
    await expect(ask).toContainText('아직 답하지 않은 복약 체크');
    await ask.getByRole('button', { name: '옮기기' }).click();
    await showing(page, '나래');
    await expect(page.getByText(DROPPED)).toBeVisible();
    await page.waitForTimeout(1_000);
    await expect(page.getByRole('alertdialog')).toHaveCount(0);
    for (const rx of s.prescriptions) expect(await savedCount(rx, '아침')).toBe(0);
    await switchChild(page, '가온');
    await giveOnHome(page, '아침');
    for (let i = 0; i < 2; i += 1) await question(page).getByRole('button', { name: '체크하지 않기' }).click();
    await expect(page.getByRole('alertdialog')).toHaveCount(0);
  });

  test('푸시의 아이를 확인하는 동안 온 질문은 가려진 채 눌리지 않고, 확인이 끝나면 보인다', async ({ page }) => {
    const s = await seed();
    await openHome(page, s);
    let answer;
    const asked = new Promise((resolve) => { answer = resolve; });
    let saves = 0;
    await onSave(page, async (route, n) => {
      saves = n;
      await asked;
      await route.fulfill(sameIngredient);
    });
    await giveOnHome(page, '아침');
    await expect.poll(() => saves).toBe(1);
    let fail;
    const failed = new Promise((resolve) => { fail = resolve; });
    await page.route(CHILDREN, async (route) => {
      await failed;
      await route.abort();
    });
    await tapPush(page, s.children.나래);
    await expect(page.getByText(CHECKING)).toBeVisible();
    answer();
    await page.waitForTimeout(1000);
    await page.keyboard.press('Enter');
    await page.waitForTimeout(500);
    expect(saves).toBe(1); // '그래도 체크하기'가 눌리면 한 번 더 저장해요
    expect(await page.evaluate(() => document.activeElement.textContent)).toBe(CHECKING);
    fail();
    await page.getByRole('alertdialog', { name: '알림의 아이를 불러오지 못했어요' }).getByRole('button', { name: '닫기' }).first().click();
    await expect(question(page).getByRole('button', { name: '체크하지 않기' })).toBeFocused();
    await question(page).getByRole('button', { name: '체크하지 않기' }).click();
    await expect(page.getByRole('alertdialog')).toHaveCount(0);
  });

  test('옮긴 뒤에 온 질문은 띄우지 않고, 체크하지 않았다고 알린다', async ({ page }) => {
    const s = await seed();
    await openHome(page, s);
    let release;
    const moved = new Promise((resolve) => { release = resolve; });
    let saves = 0;
    await onSave(page, async (route, n) => {
      saves = n;
      await moved;
      await route.fulfill(sameIngredient);
    });
    await giveOnHome(page, '아침');
    await expect.poll(() => saves).toBe(1);
    await tapPush(page, s.children.나래);
    await showing(page, '나래');
    release();
    await expect(page.getByText(DROPPED)).toBeVisible();
    await expect(page.getByRole('alertdialog')).toHaveCount(0);
    expect(await savedCount(s.prescriptions[0], '아침')).toBe(0);
  });
});

test.describe('종 알림', () => {
  /**
   * 아침 알림을 가온 08:53, 나래 08:52로 바꿔요. 점심과 저녁 알림은 아직 오지 않았어요.
   * 로그인은 실제 시각부터 12시간만 쓸 수 있어요. 화면 시계를 낮 12시 뒤로 맞추면 새벽에 돌릴 때 만료된 로그인이 돼요.
   */
  const openAt = async (page, time) => {
    const s = await seed();
    for (const [id, morning] of [[s.prescriptions[0].id, '08:53'], [s.narae_prescription.id, '08:52']]) {
      expect((await api(`/prescriptions/${id}/alarms`, s.owner, { method: 'PATCH', body: JSON.stringify({ times: { 아침: morning } }) })).ok).toBe(true);
    }
    await page.clock.install({ time: new Date(`${s.today}T${time}+09:00`) });
    await page.addInitScript((token) => localStorage.setItem('access_token', token), s.owner.token);
    await page.goto('/home');
    return s;
  };

  test('두 아이의 알림이 1분 차이여도 각각 정각에 생긴다', async ({ page }) => {
    await openAt(page, '08:52:20');
    await bellCount(page, 1);
    await page.clock.pauseAt(new Date(await page.evaluate(() => new Date().setHours(8, 52, 58, 0))));
    await bellCount(page, 1);
    await page.clock.runFor(2_100);
    await bellCount(page, 2);
  });

  test('뒤에 있던 앱으로 돌아오면 바로 다시 확인한다', async ({ page }) => {
    await openAt(page, '08:52:20');
    await bellCount(page, 1);
    // 뒤에 있는 동안 타이머가 멈춘 휴대폰처럼, 시계만 옮기고 타이머는 돌리지 않아요.
    await page.clock.setFixedTime(new Date(await page.evaluate(() => new Date().setHours(8, 53, 5, 0))));
    await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
    await bellCount(page, 2);
  });
});
