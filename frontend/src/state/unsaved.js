/**
 * 새로고침하면 사라지는 값이 있는지 한곳에서 물어요. RefreshGuard가 이 목록으로 당겨서 새로고침과 브라우저 새로고침을 한 번 막아요.
 * 메모리에만 있는 값을 가진 곳이 스스로 알려요. 화면 안의 값은 useUnsaved, 화면 밖 저장소(fe2Draft)는 addUnsavedSource.
 */
import { useEffect } from 'react';

const sources = new Map(); // label() → 화면을 옮겨도 남는지
const listeners = new Set();

/** 사라질 값이 생기거나 없어졌을 수 있을 때 불러요. */
export const notifyUnsaved = () => listeners.forEach((listener) => listener());

export function subscribeUnsaved(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/**
 * label(): 지금 사라질 값이 있으면 보호자에게 보여 줄 이름, 없으면 null. 반환값을 부르면 빠져요.
 * keptOnMove: 새로고침하면 사라지지만 앱 안에서 다른 화면에 다녀와도 남는 값.
 */
export function addUnsavedSource(label, { keptOnMove = false } = {}) {
  sources.set(label, keptOnMove);
  notifyUnsaved();
  return () => {
    sources.delete(label);
    notifyUnsaved();
  };
}

const labelsOf = (entries) => [...new Set(entries.map(([source]) => source()).filter(Boolean))];
/** 새로고침하면 사라지는 값의 이름 */
export const unsavedLabels = () => labelsOf([...sources]);
/** 앱 안에서 화면을 옮기기만 해도 사라지는 값의 이름 */
export const leavingLabels = () => labelsOf([...sources].filter(([, keptOnMove]) => !keptOnMove));

/** when인 동안 label을 사라질 값으로 알려요. */
export function useUnsaved(label, when) {
  useEffect(() => (when ? addUnsavedSource(() => label) : undefined), [label, when]);
}
