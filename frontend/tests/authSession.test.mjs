import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';

const jwt = (payload) => `h.${Buffer.from(JSON.stringify(payload)).toString('base64url')}.s`;
const later = () => Math.floor(Date.now() / 1000) + 12 * 3600;
const memoryStorage = () => {
  const map = new Map();
  return { getItem: (k) => map.get(k) ?? null, setItem: (k, v) => map.set(k, String(v)), removeItem: (k) => map.delete(k) };
};
const define = (name, value) => Object.defineProperty(globalThis, name, { configurable: true, writable: true, value });

let loads = 0;
/** 화면을 새로 불러온 것처럼 모듈을 다시 읽어요. */
const openPage = () => {
  define('window', new EventTarget());
  define('document', new EventTarget());
  loads += 1;
  return import(`../src/api/authSession.js?load=${loads}`);
};

beforeEach(() => {
  define('localStorage', memoryStorage());
  define('sessionStorage', memoryStorage());
});

test('앱을 닫았다 열어도 12시간 안이면 로그인이 유지되고, 지나면 만료된다', async () => {
  (await openPage()).saveToken(jwt({ guardian_id: 1, exp: later() }));
  define('sessionStorage', memoryStorage()); // 탭을 닫으면 sessionStorage만 비워져요
  const reopened = await openPage();
  assert.equal(reopened.hasValidToken(), true);
  assert.equal(reopened.guardianIdOf(), '1');
  reopened.saveToken(jwt({ guardian_id: 1, exp: Math.floor(Date.now() / 1000) - 1 }));
  assert.equal(reopened.hasValidToken(), false);
});

test('clearToken은 예전 버전이 탭에 남긴 토큰까지 지운다', async () => {
  const auth = await openPage();
  auth.saveToken(jwt({ guardian_id: 1, exp: later() }));
  sessionStorage.setItem('access_token', 'old');
  auth.clearToken();
  assert.equal(auth.readToken(), null);
  assert.equal(sessionStorage.getItem('access_token'), null);
});

for (const [name, change, expected] of [
  ['다른 탭에서 로그아웃하면 새로 불러온다', () => localStorage.removeItem('access_token'), 1],
  ['다른 탭에서 다른 계정으로 로그인하면 새로 불러온다', () => localStorage.setItem('access_token', jwt({ guardian_id: 2, exp: later() })), 1],
  ['같은 계정으로 다시 로그인하면 그대로 둔다', () => localStorage.setItem('access_token', jwt({ guardian_id: 1, exp: later() + 60 })), 0],
]) {
  test(name, async () => {
    localStorage.setItem('access_token', jwt({ guardian_id: 1, exp: later() }));
    const auth = await openPage();
    let calls = 0;
    const stop = auth.watchAccountChange(() => { calls += 1; });
    change();
    window.dispatchEvent(new Event('storage'));
    document.dispatchEvent(new Event('visibilitychange')); // 두 번 알려도 한 번만 불러와요
    assert.equal(calls, expected);
    assert.equal(auth.isAccountChanged(), expected === 1);
    stop();
  });
}

test('로그인하기 전에 연 탭도 앱 화면으로 넘어온 뒤 계정이 바뀌면 새로 불러온다', async () => {
  const auth = await openPage();
  localStorage.setItem('access_token', jwt({ guardian_id: 1, exp: later() }));
  let calls = 0;
  const stop = auth.watchAccountChange(() => { calls += 1; });
  localStorage.setItem('access_token', jwt({ guardian_id: 2, exp: later() }));
  window.dispatchEvent(new Event('storage'));
  assert.equal(calls, 1);
  stop();
});

test('다른 탭에서 계정이 바뀌면 이전 화면의 요청에 새 계정 토큰을 쓰지 않고, 새 로그인도 지우지 않는다', async () => {
  localStorage.setItem('access_token', jwt({ guardian_id: 1, exp: later() }));
  const auth = await openPage();
  const next = jwt({ guardian_id: 2, exp: later() });
  localStorage.setItem('access_token', next);
  assert.equal(auth.readToken(), null);
  // 로그인 화면은 이 값이 false면 토큰을 지워요. 새 로그인이 지워지지 않게 true여야 해요.
  assert.equal(auth.hasValidToken(), true);
  assert.equal(localStorage.getItem('access_token'), next);
});

for (const [name, next, kept, to] of [
  ['다른 계정으로 로그인한 뒤 이전 요청의 401이 와도 새 로그인을 지우지 않는다', { guardian_id: 2, exp: later() }, true, '/'],
  ['같은 계정으로 다시 로그인한 뒤 이전 요청의 401이 와도 새 로그인을 지우지 않는다', { guardian_id: 1, exp: later() + 60 }, true, '/'],
  ['그사이 로그인이 바뀌지 않았으면 401에 토큰을 지우고 로그인 화면으로 간다', null, false, '/login?reason=expired'],
]) {
  test(name, async () => {
    localStorage.setItem('access_token', jwt({ guardian_id: 1, exp: later() }));
    const auth = await openPage();
    let moved = null;
    window.location = { replace: (url) => { moved = url; } };
    if (next) localStorage.setItem('access_token', jwt(next));
    auth.handleUnauthorized();
    assert.equal(localStorage.getItem('access_token') !== null, kept);
    assert.equal(moved, to);
  });
}

test('만료로 로그인 화면에 갈 때는 누른 알림의 번호를 남기고, 되살아난 화면에서 다른 계정이면 새로 불러온다', async () => {
  localStorage.setItem('access_token', jwt({ guardian_id: 1, exp: later() }));
  const auth = await openPage();
  window.location = { replace: () => {} };
  const held = () => sessionStorage.getItem('pillymate.pushChild');
  sessionStorage.setItem('pillymate.pushChild', '{"childId":"7"}');
  let calls = 0;
  const stop = auth.watchAccountChange(() => { calls += 1; });
  auth.handleUnauthorized();
  document.dispatchEvent(new Event('visibilitychange')); // 화면을 떠날 때 브라우저가 보내요
  assert.equal(calls, 0);
  assert.equal(held(), '{"childId":"7"}');
  localStorage.setItem('access_token', jwt({ guardian_id: 2, exp: later() }));
  window.dispatchEvent(new Event('pageshow')); // 뒤로가기로 되살아난 화면
  assert.equal(calls, 1);
  assert.equal(held(), null);
  stop();
});
