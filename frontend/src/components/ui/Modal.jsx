import { useId, useRef } from 'react';
import { X } from 'lucide-react';
import { IconButton } from './Button.jsx';
import { DIALOG_PANEL } from './DialogActions.jsx';
import { useDialog } from './useDialog.js';
import { useLastOpen, usePresence } from './usePresence.js';

/**
 * 기본은 640px부터 최대 폭 560px, compact는 768px부터 최대 폭 480px로 가운데에 열려요.
 * 그보다 좁으면 화면 아래에서 열려요.
 * 머리: 제목 18 Bold + 닫기 버튼. 본문은 길면 안쪽에서 스크롤돼요.
 * closeDisabled가 켜지면 Esc, 바깥 누르기, 닫기 버튼을 모두 막아요.
 * keepOnBackdrop가 켜지면 바깥 누르기만 막아요.
 */
export function Modal({ open, onClose, closeDisabled = false, keepOnBackdrop = false, compact = false, title, description, children, className = '' }) {
  const panelRef = useRef(null);
  const id = useId();
  const close = closeDisabled ? () => {} : onClose;
  useDialog(open, close, panelRef);
  // 닫을 때 사라지는 움직임(180ms)이 끝날 때까지 마지막 내용을 그대로 그려 둬요.
  const [mounted, closing] = usePresence(open);
  const shown = useLastOpen(open, { title, description, children });
  if (!mounted) return null;

  const position = compact ? 'md:items-center md:p-4' : 'sm:items-center sm:p-4';
  const panel = compact
    ? 'md:max-h-full md:max-w-[480px] md:rounded-2xl md:pb-0'
    : 'max-w-[560px] sm:max-h-full sm:rounded-2xl sm:pb-0';
  const animation = compact
    ? (closing ? 'animate-sheet-out md:animate-pop-out' : 'animate-sheet-in md:animate-pop-in')
    : (closing ? 'animate-sheet-out sm:animate-pop-out' : 'animate-sheet-in sm:animate-pop-in');

  return (
    <div className={`fixed inset-0 z-50 flex items-end justify-center ${position} ${closing ? 'pointer-events-none' : ''}`} inert={closing ? '' : undefined}>
      <div className={`absolute inset-0 bg-ink/50 ${closing ? 'animate-fade-out' : 'animate-fade-in'}`} onClick={keepOnBackdrop ? undefined : close} aria-hidden />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={`${id}-title`}
        aria-describedby={shown.description ? `${id}-desc` : undefined}
        // 모바일은 아래에서 살짝 올라오는 바텀시트, 넓은 화면은 가운데에서 살짝 커지며 나타나요.
        className={`${DIALOG_PANEL} relative flex max-h-[92dvh] w-full flex-col overflow-hidden rounded-t-2xl bg-surface text-left pb-[env(safe-area-inset-bottom)] shadow-raised ${panel} ${animation} ${className}`}
      >
        <div className="flex items-center gap-2 border-b border-line py-2.5 pl-5 pr-2">
          <div className="flex min-w-0 flex-1 flex-col">
            <h2 id={`${id}-title`} className={compact ? 'break-words text-18 font-bold' : 'truncate text-18 font-bold'}>{shown.title}</h2>
            {shown.description && <p id={`${id}-desc`} className="truncate text-13 text-muted">{shown.description}</p>}
          </div>
          <IconButton icon={X} label="닫기" tone="quiet" size={20} onClick={close} disabled={closeDisabled} />
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain">{shown.children}</div>
      </div>
    </div>
  );
}
