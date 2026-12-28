import assert from 'node:assert/strict';
import { test } from 'node:test';
import { addUnsavedSource, leavingLabels, unsavedLabels } from '../src/state/unsaved.js';

test('앱 안에서 옮겨도 남는 값은 새로고침할 때만 묻는다', () => {
  const removePhoto = addUnsavedSource(() => '고른 사진', { keptOnMove: true });
  const removeText = addUnsavedSource(() => '적던 글');
  assert.deepEqual(unsavedLabels(), ['고른 사진', '적던 글']);
  assert.deepEqual(leavingLabels(), ['적던 글']);
  removeText();
  assert.deepEqual(leavingLabels(), []);
  removePhoto();
  assert.deepEqual(unsavedLabels(), []);
});
