import { test } from 'node:test';
import assert from 'node:assert/strict';
import { durTabooDescription, durTabooGuidance } from '../src/components/home/interactionCopy.js';

test('조건 없는 병용금기와 조건부 병용금기 문구를 구분한다', () => {
  assert.match(durTabooDescription({ conditions: [], hasUnconditional: true }), /함께 쓰면 안 되는 조합\(병용금기\)/);
  assert.match(durTabooDescription({ conditions: ['조건 원문'], hasUnconditional: false }), /조건이 있는 병용금기/);
  // 한 쌍에 조건 없는 금기도 있으면 조건부 경고로 낮추지 않는다.
  assert.match(durTabooDescription({ conditions: ['조건 원문'], hasUnconditional: true }), /함께 쓰면 안 되는 조합/);
});

test('병용금기에만 상담 및 응급 안내를 제공한다', () => {
  assert.equal(durTabooGuidance([]), null);
  assert.equal(durTabooGuidance([{ kind: 'same_ingredient' }, { kind: 'efficacy_duplicate' }]), null);
  const guidance = durTabooGuidance([{ kind: 'dur_taboo' }]);
  assert.match(guidance.consult, /임의로 중단하거나 변경하지 마세요/);
  assert.match(guidance.consult, /다음 사용 전에/);
  assert.match(guidance.consult, /의료기관이나 약사/);
  assert.match(guidance.emergency, /즉시 119/);
  assert.match(guidance.emergency, /응급처치를 늦추지 마세요/);
});


test('집 약끼리 병용금기는 처방 언급 없이 약사 확인을 안내한다', () => {
  const home = { source: 'home' };
  const prescription = { source: 'prescription' };
  const guidance = durTabooGuidance([
    { kind: 'dur_taboo', a: home, b: home },
    { kind: 'same_ingredient', a: prescription, b: home },
  ]);
  assert.match(guidance.consult, /다음 사용 전에 약사에게/);
  assert.doesNotMatch(guidance.consult, /처방|의료기관/);
  assert.match(guidance.emergency, /즉시 119/);
});

test('처방 약이 있는 병용금기는 기존 안내를 유지한다', () => {
  const home = { source: 'home' };
  const prescription = { source: 'prescription' };
  const guidance = durTabooGuidance([
    { kind: 'dur_taboo', a: home, b: home },
    { kind: 'dur_taboo', a: prescription, b: home },
  ]);
  assert.match(guidance.consult, /처방받은 약을 임의로 중단하거나 변경하지 마세요/);
  assert.match(guidance.emergency, /즉시 119/);
});
