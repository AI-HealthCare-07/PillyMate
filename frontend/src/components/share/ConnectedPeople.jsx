import { ChevronRight } from 'lucide-react';
import { Avatar } from '../ui/misc.jsx';

/** 연결된 사람 목록 — 카드 밖에 제목과 인원, 카드 안에 사람마다 한 줄 */
export function ConnectedPeople({ title, count, max, emptyText, children }) {
  return (
    <section className="flex flex-col gap-2.5">
      <div className="flex items-center justify-between px-1">
        <h2 className="text-17 font-bold">{title}</h2>
        <span className="text-14 text-muted">{count}/{max}명</span>
      </div>
      <div className="divide-y divide-line rounded-2xl border border-line bg-surface px-4">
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
      className="flex min-h-[76px] w-full items-center gap-3.5 py-3 text-left"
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
