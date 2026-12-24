import { useId, useRef } from 'react';
import { X } from 'lucide-react';
import { IconButton } from './Button.jsx';
import { DIALOG_PANEL } from './DialogActions.jsx';
import { useDialog } from './useDialog.js';
import { useLastOpen, usePresence } from './usePresence.js';

const ignore = () => {};

/**
 * 알럿 다이얼로그 — 사용자가 안의 버튼이나 우측 상단 X를 눌러야만 닫혀요.
 * Modal과 달리 Esc·바깥 누르기로는 닫히지 않아요. onClose는 아무것도 하지 않고 닫는 동작이에요.
 * 열려 있는 동안 뒤 화면은 덮개가 클릭을 막고, Tab 이동은 다이얼로그 안에 갇혀요.
 * 그래서 children에는 포커스할 수 있는 요소로 보이는 버튼만 넣어 주세요 (숨긴 input은 바깥에 두기).
 */
export function AlertDialog({ open, onClose, closeDisabled = false, title, description, children }) {
  const panelRef = useRef(null);
  const id = useId();
  useDialog(open, ignore, panelRef);
  const [mounted, closing] = usePresence(open);
  const shown = useLastOpen(open, { title, description, children });
  if (!mounted) return null;

  return (
    <div className={`fixed inset-0 z-50 flex items-center justify-center p-4 ${closing ? 'pointer-events-none' : ''}`} inert={closing ? '' : undefined}>
      <div className={`absolute inset-0 bg-ink/50 ${closing ? 'animate-fade-out' : 'animate-fade-in'}`} aria-hidden />
      <div
        ref={panelRef}
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={`${id}-title`}
        aria-describedby={`${id}-desc`}
        className={`${DIALOG_PANEL} relative flex max-h-full w-full max-w-[480px] flex-col gap-5 overflow-y-auto overscroll-contain rounded-2xl bg-surface p-6 shadow-raised ${closing ? 'animate-pop-out' : 'animate-pop-in'}`}
      >
        <div className="flex flex-col gap-1.5">
          <h2 id={`${id}-title`} className="break-keep text-pretty pr-9 text-20 font-bold">{shown.title}</h2>
          <p id={`${id}-desc`} className="break-keep text-pretty text-15 text-muted">{shown.description}</p>
        </div>
        {shown.children}
        {/* 첫 버튼에 가던 포커스가 그대로이도록 DOM에서는 맨 뒤에 둬요. */}
        {onClose && <IconButton icon={X} label="닫기" tone="quiet" size={20} onClick={onClose} disabled={closeDisabled} className="absolute right-3 top-3.5" />}
      </div>
    </div>
  );
}
