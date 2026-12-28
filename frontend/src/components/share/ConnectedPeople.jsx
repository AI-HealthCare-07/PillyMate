import { ChevronRight } from 'lucide-react';
import { Avatar } from '../ui/misc.jsx';

/** 연결된 사람 목록 — 카드 안의 한 묶음이에요. 제목과 인원 아래에 사람마다 한 줄 */
export function ConnectedPeople({ title, count, max, emptyText, children }) {
  return (
    <section className="flex flex-col gap-1.5 border-t border-line pt-5">
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-16 font-bold">{title}</h3>
        <span className="text-14 text-muted">{count}/{max}명</span>
      </div>
      <div>
        {count === 0 ? <p className="py-6 text-center text-14 text-muted">{emptyText}</p> : children}
      </div>
    </section>
  );
}

/** 연결된 사람 한 줄 — 누르면 볼 아이 바꾸기·연결 해제 창을 열어요. */
export function ConnectedPersonRow({ name, status, warning, onClick, disabled }) {
  return (
    <button
      type="button"
      aria-haspopup="dialog"
      disabled={disabled}
      onClick={onClick}
      className="-mx-2 flex min-h-[68px] w-[calc(100%+16px)] items-center gap-3.5 rounded-lg px-2 py-2 text-left hover:bg-paper"
    >
      <Avatar name={name} size={48} />
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="truncate text-16 font-bold">{name}</span>
        <span className="truncate text-14 text-muted">{status}</span>
        {warning && <span className="text-13 font-semibold text-danger">{warning}</span>}
      </span>
      <ChevronRight size={20} className="shrink-0 text-muted" aria-hidden />
    </button>
  );
}
