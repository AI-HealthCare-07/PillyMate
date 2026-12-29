import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';
import { clearPushTarget, decidePushMove, finishPushTarget, heldPushTarget, takePushTarget } from '../src/state/pushTarget.js';

const NOW = 1_800_000_000_000;
const MINUTE = 60_000;
const memoryStorage = () => {
  const map = new Map();
  return { getItem: (k) => map.get(k) ?? null, setItem: (k, v) => map.set(k, String(v)), removeItem: (k) => map.delete(k) };
};
const define = (name, value) => Object.defineProperty(globalThis, name, { configurable: true, writable: true, value });
let cached;
const saveInCache = (value) => cached.set('/push-target', new Response(JSON.stringify(value)));
const saveInTab = (value) => sessionStorage.setItem('pillymate.pushChild', JSON.stringify(value));

beforeEach(() => {
  cached = new Map();
  define('sessionStorage', memoryStorage());
  define('caches', { open: async () => ({ match: async (k) => cached.get(k)?.clone(), delete: async (k) => cached.delete(k) }) });
});

test('옮길지는 로그인, 새 목록, 지금 화면, 적던 글 순서로 정한다', () => {
  const base = { signedIn: true, refresh: 'fresh', inList: true, samePlace: false, labels: [] };
  assert.equal(decidePushMove({ ...base, signedIn: false }), 'wait');
  assert.equal(decidePushMove({ ...base, refresh: 'pending' }), 'wait');
  assert.equal(decidePushMove({ ...base, refresh: 'failed' }), 'failed'); // 갖고 있던 목록에 있어도
  assert.equal(decidePushMove({ ...base, inList: false }), 'missing');
  assert.equal(decidePushMove({ ...base, samePlace: true, labels: ['적던 글'] }), 'stay');
  assert.equal(decidePushMove({ ...base, labels: ['적던 글'] }), 'ask');
  assert.equal(decidePushMove(base), 'move');
});

test('누른 지 10분이 지난 번호는 어느 저장소에 있든 버린다', async () => {
  for (const save of [saveInCache, saveInTab]) {
    save({ childId: '7', at: NOW - 10 * MINUTE + 1000 });
    assert.deepEqual(await takePushTarget(NOW), { childId: '7', at: NOW - 10 * MINUTE + 1000 });
    await clearPushTarget();
    save({ childId: '7', at: NOW - 10 * MINUTE - 1000 });
    assert.equal(await takePushTarget(NOW), null);
    assert.equal(heldPushTarget(NOW), null);
  }
});

test('투약확인서 푸시는 열 화면도 넘기고, 모르는 화면 이름은 버린다', async () => {
  saveInCache({ childId: '7', at: NOW, view: 'daycare' });
  assert.deepEqual(await takePushTarget(NOW), { childId: '7', at: NOW, view: 'daycare' });
  await clearPushTarget();
  saveInTab({ childId: '7', at: NOW, view: '/account/withdraw' });
  assert.deepEqual(heldPushTarget(NOW), { childId: '7', at: NOW });
});

test('새 창용 번호는 한 번만 꺼내고, 로그인을 기다리는 동안에도 10분이 지나면 버린다', async () => {
  saveInCache({ childId: '7', at: NOW });
  await takePushTarget(NOW);
  assert.equal(cached.size, 0);
  assert.equal(heldPushTarget(NOW + 9 * MINUTE)?.childId, '7');
  assert.equal(await takePushTarget(NOW + 11 * MINUTE), null);
});

test('저장소가 느려 두 곳에서 함께 꺼내도 둘 다 같은 번호를 받는다', async () => {
  saveInCache({ childId: '7', at: NOW });
  const taken = await Promise.all([takePushTarget(NOW), takePushTarget(NOW)]);
  assert.deepEqual(taken.map((t) => t?.childId), ['7', '7']);
  assert.equal(heldPushTarget(NOW)?.childId, '7');
});

test('두 번호가 있으면 나중에 누른 아이를 쓴다', async () => {
  saveInCache({ childId: '7', at: NOW - 1000 });
  saveInTab({ childId: '8', at: NOW });
  assert.equal((await takePushTarget(NOW)).childId, '8');
  saveInCache({ childId: '7', at: NOW + 1000 });
  assert.equal((await takePushTarget(NOW + 1000)).childId, '7');
});

test('지우면 두 저장소가 모두 비고, 번호가 아닌 값과 막힌 저장소는 없는 것으로 본다', async () => {
  saveInCache({ childId: '7', at: NOW });
  saveInTab({ childId: '8', at: NOW });
  await clearPushTarget();
  assert.equal(await takePushTarget(NOW), null);
  for (const childId of ['../x', '0', '-1', '1.5', null]) {
    saveInTab({ childId, at: NOW });
    assert.equal(await takePushTarget(NOW), null);
  }
  define('caches', undefined);
  define('sessionStorage', undefined);
  assert.equal(await takePushTarget(NOW), null);
  await clearPushTarget();
});

/** 부르기 전까지 답하지 않는 저장소 */
const slowCache = () => {
  const { open } = caches;
  let release;
  const ready = new Promise((resolve) => { release = resolve; });
  define('caches', { open: () => ready.then(open) });
  return release;
};

test('저장소가 늦게 답해도, 다 쓴 번호보다 먼저 누른 번호는 되살아나지 않는다', async () => {
  saveInCache({ childId: '7', at: NOW - 1000 });
  const release = slowCache();
  const taking = takePushTarget(NOW);
  saveInTab({ childId: '8', at: NOW }); // 그사이 메시지로 온 번호
  finishPushTarget(NOW);
  release();
  assert.equal(await taking, null);
  assert.equal(heldPushTarget(NOW), null);
});

test('다 쓴 번호보다 나중에 누른 번호는 저장소가 늦게 답해도 남는다', async () => {
  saveInCache({ childId: '7', at: NOW + 2000 });
  const release = slowCache();
  const taking = takePushTarget(NOW + 2000);
  finishPushTarget(NOW + 1000);
  release();
  assert.equal((await taking)?.childId, '7');
  assert.equal(heldPushTarget(NOW + 2000)?.childId, '7');
});

test('로그아웃처럼 모두 지운 뒤에는 늦게 온 번호도 남지 않는다', async () => {
  saveInCache({ childId: '7', at: NOW + 3000 });
  const release = slowCache();
  const taking = takePushTarget(NOW + 3000);
  const clearing = clearPushTarget();
  release();
  await clearing;
  assert.equal(await taking, null);
  assert.equal(heldPushTarget(NOW + 3000), null);
});
