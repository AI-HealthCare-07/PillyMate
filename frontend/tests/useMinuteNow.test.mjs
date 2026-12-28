import assert from 'node:assert/strict';
import { test } from 'node:test';
import { msToNextMinute } from '../src/state/useMinuteNow.js';

test('다음 분의 0초 바로 뒤에 다시 본다', () => {
  assert.equal(msToNextMinute(Date.parse('2026-12-28T18:52:30.000+09:00')), 30_050);
  assert.equal(msToNextMinute(Date.parse('2026-12-28T18:53:00.000+09:00')), 60_050);
  assert.equal(msToNextMinute(Date.parse('2026-12-28T18:52:59.999+09:00')), 51);
});
