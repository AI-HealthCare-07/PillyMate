import assert from 'node:assert/strict';
import { test } from 'node:test';
import { deletePrescription, fetchChildPrescriptions, fetchPrescriptionDetail } from '../src/api/prescriptionRecords.js';

test('처방 조회 시간 제한 및 재시도', async (t) => {
  const originals = {
    fetch: globalThis.fetch,
    setTimeout: globalThis.setTimeout,
    clearTimeout: globalThis.clearTimeout,
    sessionStorage: Object.getOwnPropertyDescriptor(globalThis, 'sessionStorage'),
  };
  const timers = new Set();
  Object.defineProperty(globalThis, 'sessionStorage', {
    configurable: true,
    value: { getItem: () => 'test-token' },
  });
  globalThis.setTimeout = (callback, delay) => {
    assert.equal(delay, 20_000);
    timers.add(callback);
    return callback;
  };
  globalThis.clearTimeout = (callback) => timers.delete(callback);
  t.after(() => {
    globalThis.fetch = originals.fetch;
    globalThis.setTimeout = originals.setTimeout;
    globalThis.clearTimeout = originals.clearTimeout;
    if (originals.sessionStorage) Object.defineProperty(globalThis, 'sessionStorage', originals.sessionStorage);
    else delete globalThis.sessionStorage;
  });

  const hang = (signal) => new Promise((_, reject) => {
    signal.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')), { once: true });
  });
  const expire = () => {
    assert.equal(timers.size, 1);
    [...timers][0]();
  };
  for (const [name, load, fetchMock] of [
    ['목록 응답 없음', () => fetchChildPrescriptions(1), (_, { signal }) => hang(signal)],
    ['상세 본문 응답 없음', () => fetchPrescriptionDetail(2), async (_, { signal }) => ({
      status: 200, ok: true, json: () => hang(signal),
    })],
  ]) {
    await t.test(name, async () => {
      globalThis.fetch = fetchMock;
      const pending = load();
      await Promise.resolve();
      const rejection = assert.rejects(pending, { name: 'PrescriptionRecordsError', message: /다시 시도/ });
      expire();
      await rejection;
      assert.equal(timers.size, 0);
      globalThis.fetch = async () => ({ status: 200, ok: true, json: async () => [] });
      assert.deepEqual(await load(), []);
      assert.equal(timers.size, 0);
    });
  }
  await t.test('일반 서버 오류 및 타이머 정리', async () => {
    globalThis.fetch = async () => ({ status: 503, ok: false, json: async () => ({ detail: '조회 실패' }) });
    await assert.rejects(fetchChildPrescriptions(1), { status: 503, message: '조회 실패' });
    assert.equal(timers.size, 0);
  });
  await t.test('삭제는 조회 시간 제한을 적용하지 않음', async () => {
    globalThis.fetch = async (_, options) => {
      assert.equal(options.method, 'DELETE');
      assert.equal(options.signal, undefined);
      assert.equal(timers.size, 0);
      return { status: 204 };
    };
    assert.equal(await deletePrescription(2), null);
  });
});
