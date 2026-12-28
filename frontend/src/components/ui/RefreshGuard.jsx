import { useEffect, useState } from 'react';
import { isAccountChanged, readToken } from '../../api/authSession.js';
import { subscribeUnsaved, unsavedLabels } from '../../state/unsaved.js';
import { AlertDialog } from './AlertDialog.jsx';
import { Button } from './Button.jsx';
import { DialogActions } from './DialogActions.jsx';

const PULL = 80; // 이만큼(px) 당기고 놓으면 물어봐요.
let leaving = false; // 창에서 '새로고침'을 눌렀으면 브라우저가 또 묻지 않게 해요.

/** 문서와 손가락 아래의 안쪽 스크롤 영역이 모두 맨 위인지 */
function atTop(target) {
  if (window.scrollY > 0) return false;
  for (let el = target; el && el !== document.body; el = el.parentElement) {
    if (el.scrollTop > 0) return false;
  }
  return true;
}

// 손가락 움직임을 직접 받는 곳(서명 칸, 슬라이더)은 건드리지 않아요.
const ownsGesture = (target) => Boolean(target.closest?.('canvas, .touch-none, input[type="range"]'));

/**
 * 새로고침으로 사라지는 값이 있을 때만 새로고침을 한 번 막아요. 없으면 아무것도 듣지 않아 브라우저 기본 동작 그대로예요.
 * - 당겨서 새로고침: 브라우저가 시작한 뒤에는 끼어들 수 없어서, 맨 위에서 아래로 당기면 기본 동작을 막고 직접 받아
 *   무엇이 사라지는지 적은 창을 띄워요.
 * - 주소창의 새로고침, 탭 닫기: beforeunload로 브라우저 확인창만 띄울 수 있어요(문구는 못 바꾸고, iOS Safari는 띄우지 않아요).
 */
export function RefreshGuard() {
  const [active, setActive] = useState(false);
  const [asking, setAsking] = useState(null); // 창에 적을 목록

  useEffect(() => {
    const update = () => setActive(unsavedLabels().length > 0);
    update();
    return subscribeUnsaved(update);
  }, []);

  useEffect(() => {
    if (!active) return undefined;
    let pull = null;

    const onStart = (e) => {
      const { target, touches } = e;
      pull = touches.length === 1 && !ownsGesture(target) && atTop(target)
        ? {
          x: touches[0].clientX,
          y: touches[0].clientY,
          down: false,
          far: false,
          // 열린 창 안에서는 당김만 막고 새 창은 띄우지 않아요.
          inDialog: Boolean(target.closest?.('[role="dialog"], [role="alertdialog"]')),
        }
        : null;
    };
    const onMove = (e) => {
      if (!pull) return;
      if (e.touches.length !== 1) {
        pull = null;
        return;
      }
      const dx = e.touches[0].clientX - pull.x;
      const dy = e.touches[0].clientY - pull.y;
      if (!pull.down) {
        if (!dx && !dy) return;
        // 위로 밀거나 옆으로 넘기는 동작은 그대로 둬요.
        if (dy <= 0 || Math.abs(dx) > dy) {
          pull = null;
          return;
        }
        pull.down = true;
      }
      // 첫 움직임부터 막아야 해요. 브라우저가 스크롤을 시작한 뒤에는 막을 수 없어요.
      if (e.cancelable) e.preventDefault();
      pull.far = dy >= PULL;
    };
    const onEnd = () => {
      if (pull?.far && !pull.inDialog) setAsking(unsavedLabels());
      pull = null;
    };
    const onCancel = () => {
      pull = null;
    };
    const warn = (e) => {
      // 로그아웃, 탈퇴, 로그인 만료는 토큰을 지운 뒤, 다른 탭의 계정 변경은 바로 화면을 새로 불러와요. 그때는 묻지 않아요.
      if (leaving || !readToken() || isAccountChanged()) return;
      e.preventDefault();
      e.returnValue = '';
    };

    document.addEventListener('touchstart', onStart, { passive: true });
    document.addEventListener('touchmove', onMove, { passive: false });
    document.addEventListener('touchend', onEnd, { passive: true });
    document.addEventListener('touchcancel', onCancel, { passive: true });
    window.addEventListener('beforeunload', warn);
    return () => {
      document.removeEventListener('touchstart', onStart);
      document.removeEventListener('touchmove', onMove);
      document.removeEventListener('touchend', onEnd);
      document.removeEventListener('touchcancel', onCancel);
      window.removeEventListener('beforeunload', warn);
    };
  }, [active]);

  const reload = () => {
    leaving = true;
    window.location.reload();
  };

  return (
    <AlertDialog onClose={() => setAsking(null)} open={Boolean(asking)} title="새로고침할까요?" description="새로고침하면 아래 내용이 사라져요.">
      <ul className="flex list-inside list-disc flex-col gap-1 rounded-xl bg-paper px-4 py-3 text-14">
        {asking?.map((label) => <li key={label}>{label}</li>)}
      </ul>
      <DialogActions>
        <Button className="w-full" onClick={reload}>새로고침</Button>
        <Button variant="secondary" className="w-full" data-autofocus onClick={() => setAsking(null)}>취소</Button>
      </DialogActions>
    </AlertDialog>
  );
}
