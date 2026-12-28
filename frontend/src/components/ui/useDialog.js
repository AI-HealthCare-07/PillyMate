import { useEffect, useRef } from 'react';

const FOCUSABLE = 'button:not([disabled]), a[href], input, textarea, select, [tabindex]:not([tabindex="-1"])';

// 겹쳐 열린 창의 수와, 처음 잠그기 전 값. 마지막 창이 닫힐 때만 풀어요.
let locks = 0;
let unlock = null;
// 열린 창을 연 순서대로 둬요. Esc와 Tab은 맨 위 창만 받아요. 아래 창까지 닫히면 적던 글이 사라져요.
const opened = [];

/**
 * 뒤 화면 스크롤 잠금. 문서가 스크롤되는 화면은 html을, 틀이 고정된 화면은 본문 영역(data-app-scroll)을 잠가요.
 * body에는 overflow를 주지 않아요. html과 body를 함께 잠그면 body가 스크롤 영역이 돼 sticky 상단 바가 사라져요.
 */
function lockScroll() {
  locks += 1;
  if (locks === 1) {
    const root = document.documentElement;
    const styled = [
      [root, 'overflow', 'hidden'],
      // 창이 열려 있는 동안에는 당겨서 새로고침하지 않아요.
      [root, 'overscrollBehavior', 'none'],
      // 데스크톱에서 스크롤 막대가 있었다면 그 자리를 남겨 화면이 옆으로 밀리지 않게 해요.
      ...(window.innerWidth > root.clientWidth ? [[root, 'scrollbarGutter', 'stable']] : []),
      ...[...document.querySelectorAll('[data-app-scroll]')].map((el) => [el, 'overflowY', 'hidden']),
    ].map(([el, key, value]) => {
      const before = el.style[key];
      el.style[key] = value;
      return [el, key, before];
    });
    unlock = () => styled.forEach(([el, key, before]) => { el.style[key] = before; });
  }
  return () => {
    locks -= 1;
    if (locks === 0) unlock();
  };
}

/**
 * 모달·드로어 공통 동작.
 * 열리면: 안쪽 첫 버튼에 포커스, 뒤 화면 스크롤 잠금, Esc로 닫기, Tab 이동을 안쪽에 가두기.
 * 닫히면: 열기 전 포커스가 있던 곳으로 돌려놔요.
 */
export function useDialog(open, onClose, panelRef) {
  // onClose는 렌더마다 새 함수일 수 있어요. 의존성에 넣으면 입력할 때마다 이 효과가 다시 돌면서
  // 포커스가 첫 버튼으로 튀어 버려요(입력칸에 글자가 안 써지는 문제). 그래서 최신 값만 ref로 들고 있어요.
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    if (!open) return undefined;
    const panel = panelRef.current;
    const opener = document.activeElement;
    const me = {};
    opened.push(me);
    const onTop = () => opened.at(-1) === me;
    // data-autofocus가 붙은 칸이 있으면 그 칸부터, 없으면 첫 버튼에 포커스해요.
    (panel?.querySelector('[data-autofocus]') ?? panel?.querySelector(FOCUSABLE) ?? panel)?.focus();
    const releaseScroll = lockScroll();

    const onKey = (e) => {
      if (!onTop()) return;
      if (e.key === 'Escape') {
        e.preventDefault();
        onCloseRef.current();
        return;
      }
      if (e.key !== 'Tab' || !panel) return;
      const items = panel.querySelectorAll(FOCUSABLE);
      if (!items.length) {
        e.preventDefault(); // 누를 것이 없는 덮개 — 뒤 화면으로 넘어가지 않게 해요.
        return;
      }
      const first = items[0];
      const last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      releaseScroll();
      const wasTop = onTop();
      opened.splice(opened.indexOf(me), 1);
      if (!wasTop) return; // 위에 열린 창의 포커스를 뺏지 않아요.
      if (opener instanceof HTMLElement && document.contains(opener)) opener.focus();
    };
  }, [open, panelRef]);
}
