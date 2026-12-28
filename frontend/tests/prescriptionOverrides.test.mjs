import assert from 'node:assert/strict';
import { test } from 'node:test';
import { retirePrescriptionOverrides } from '../src/state/prescriptionOverrides.js';

function savedState() {
  return {
    prescriptionReads: { rx1: { childId: '1', afterRead: 2 }, rx2: { childId: '2', afterRead: 2 } },
    alarmReads: { rx1: { childId: '1', afterRead: 2 }, rx2: { childId: '2', afterRead: 2 } },
    visits: [{ id: 'rx1' }, { id: 'rx2' }, { id: 'manual1' }],
    courses: [{ visitId: 'rx1' }, { visitId: 'rx2' }],
    guides: [{ visitId: 'rx1' }, { visitId: 'rx2' }],
    alarmEnabled: { rx1: false, rx2: true },
    alarmTimes: { rx1: { 아침: [8, 20] }, rx2: { 아침: [8, 0] } },
    doses: { dose1: true },
    alarmSince: { rx1: 100 },
  };
}

test('같은 아이의 성공한 최신 조회로 임시 처방·가이드·알림을 모두 걷는다', () => {
  const state = savedState();
  const next = retirePrescriptionOverrides(state, { 1: 3, 2: 2 });
  assert.deepEqual(next.visits, [{ id: 'rx2' }, { id: 'manual1' }]);
  assert.deepEqual(next.courses, [{ visitId: 'rx2' }]);
  assert.deepEqual(next.guides, [{ visitId: 'rx2' }]);
  assert.deepEqual(next.alarmEnabled, { rx2: true });
  assert.deepEqual(next.alarmTimes, { rx2: { 아침: [8, 0] } });
  assert.deepEqual(next.prescriptionReads, { rx2: state.prescriptionReads.rx2 });
  assert.deepEqual(next.alarmReads, { rx2: state.alarmReads.rx2 });
  assert.equal(next.doses, state.doses);
  assert.equal(next.alarmSince, state.alarmSince);
  assert.equal(state.visits.length, 3);
  assert.equal(retirePrescriptionOverrides(next, { 1: 3, 2: 2 }), next);
});

test('저장 전 시작한 조회나 실패하여 새 번호가 없는 조회는 임시 값을 유지한다', () => {
  const state = savedState();
  assert.equal(retirePrescriptionOverrides(state, { 1: 2, 2: 1 }), state);
  assert.equal(retirePrescriptionOverrides(state, {}), state);
});

test('알림 저장 중에는 더 나중 조회가 끝나도 임시 설정을 유지한다', () => {
  const state = savedState();
  state.alarmReads.rx1.afterRead = null;
  const next = retirePrescriptionOverrides(state, { 1: 50 });
  assert.equal(next.alarmEnabled.rx1, false);
  assert.deepEqual(next.alarmTimes.rx1, { 아침: [8, 20] });
  assert.equal(next.courses.some((c) => c.visitId === 'rx1'), false);
  next.alarmReads.rx1.afterRead = 50;
  assert.equal(retirePrescriptionOverrides(next, { 1: 50 }), next);
  assert.equal(retirePrescriptionOverrides(next, { 1: 51 }).alarmEnabled.rx1, undefined);
});

test('알림만 저장한 처방도 서버 값으로 돌아가며 다른 기록은 보존한다', () => {
  const state = savedState();
  state.prescriptionReads = {};
  const next = retirePrescriptionOverrides(state, { 1: 3 });
  assert.deepEqual(next.visits, state.visits);
  assert.deepEqual(next.guides, state.guides);
  assert.equal(next.alarmEnabled.rx1, undefined);
});
