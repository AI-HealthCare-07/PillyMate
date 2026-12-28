import { useCallback, useEffect, useId, useRef, useState } from 'react';
import { useDialog } from './useDialog.js';

/**
 * 상단 바의 펼침 메뉴(아이 전환, 알림) 공통 틀.
 * trigger({ open, toggle, props })로 버튼을 그리고, children({ close })로 내용을 그려요.
 * 패널은 가장 가까운 relative 조상(상단 바) 오른쪽에 붙어서, 좁은 화면에서도 밖으로 넘치지 않아요.
 * Esc·바깥 누르기로 닫히고, 열려 있는 동안 Tab 이동을 패널 안에 가둬요.
 * 바깥 누르기는 문서 전체에서 들어요. 상단 바(backdrop-blur)가 fixed 자식의 기준이 되어서,
 * 화면을 덮는 투명 막을 깔면 상단 바만 덮이고 본문을 눌러도 닫히지 않았어요.
 */
export function Popover({ label, trigger, children, className = '' }) {
  const [open, setOpen] = useState(false);
  const panelRef = useRef(null);
  const triggerRef = useRef(null);
  const id = useId();
  const close = useCallback(() => setOpen(false), []);
  useDialog(open, close, panelRef);

  useEffect(() => {
    if (!open) return undefined;
    // 패널과 여는 버튼 밖을 누르면 닫아요. 여는 버튼은 toggle이 닫으니 여기서는 빼요(두 번 닫혔다 다시 열리지 않게).
    const onPointerDown = (e) => {
      if (panelRef.current?.contains(e.target) || triggerRef.current?.contains(e.target)) return;
      close();
    };
    document.addEventListener('pointerdown', onPointerDown);
    return () => document.removeEventListener('pointerdown', onPointerDown);
  }, [open, close]);

  return (
    <>
      {trigger({
        open,
        toggle: () => setOpen((v) => !v),
        props: { ref: triggerRef, 'aria-haspopup': 'dialog', 'aria-expanded': open, 'aria-controls': id },
      })}
      <div
        ref={panelRef}
        id={id}
        role="dialog"
        aria-label={label}
        inert={open ? undefined : ''}
        className={`absolute right-3 top-[calc(100%+8px)] z-50 max-w-[calc(100vw-24px)] origin-top-right rounded-2xl border border-line bg-surface text-ink shadow-raised transition duration-150 lg:right-0 ${open ? 'scale-100 opacity-100' : 'pointer-events-none scale-95 opacity-0'} ${className}`}
      >
        {children({ close })}
      </div>
    </>
  );
}
