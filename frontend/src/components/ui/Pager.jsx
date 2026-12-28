import { useEffect, useRef } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';

export const PAGE_SIZE = 10;
const SHOWN = 5; // 한 번에 보이는 번호 수. 휴대폰 320px에서도 한 줄에 들어가요.

/** 목록에서 지금 쪽만 잘라요. 지워서 쪽이 줄면 마지막 쪽을 보여요. */
export function pageOf(list, page) {
  const pages = Math.max(1, Math.ceil(list.length / PAGE_SIZE));
  const current = Math.min(Math.max(1, page), pages);
  return { page: current, pages, rows: list.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE) };
}

const cell = 'flex h-11 min-w-0 max-w-11 flex-1 items-center justify-center rounded-md text-15';

/** 쪽 번호. 한 쪽뿐이면 보이지 않아요. 쪽을 바꾸면 topRef(목록의 시작)로 올라가서 첫 줄부터 보여요. */
export function Pager({ page, pages, onPage, topRef, label }) {
  const moved = useRef(false);
  useEffect(() => {
    if (!moved.current) return;
    moved.current = false;
    // 목록의 시작이 상단 바에 가려졌을 때만 올려요.
    if (topRef.current && topRef.current.getBoundingClientRect().top < 56) topRef.current.scrollIntoView({ block: 'start', behavior: 'instant' });
  }, [page, topRef]);
  if (pages <= 1) return null;

  const go = (next) => {
    if (next < 1 || next > pages || next === page) return;
    moved.current = true;
    onPage(next);
  };
  const first = Math.max(1, Math.min(page - Math.floor(SHOWN / 2), pages - SHOWN + 1));
  const numbers = Array.from({ length: Math.min(SHOWN, pages) }, (_, i) => first + i);
  // 끝에 닿아도 초점을 잃지 않게 disabled 대신 aria-disabled를 써요.
  const arrow = (Icon, name, next) => {
    const off = next < 1 || next > pages;
    return (
      <button type="button" aria-label={name} aria-disabled={off} onClick={() => go(next)} className={`${cell} ${off ? 'cursor-default text-faint opacity-50' : 'text-ink hover:bg-quiet'}`}>
        <Icon size={20} strokeWidth={1.75} aria-hidden />
      </button>
    );
  };
  return (
    <nav aria-label={`${label} 쪽 번호`} className="flex items-center justify-center gap-1">
      {arrow(ChevronLeft, '이전 쪽', page - 1)}
      {numbers.map((n) => (
        <button
          key={n}
          type="button"
          aria-label={`${n}쪽`}
          aria-current={n === page ? 'page' : undefined}
          onClick={() => go(n)}
          className={`${cell} tabular-nums ${n === page ? 'bg-brand-soft font-bold text-brand' : 'font-medium text-muted hover:bg-quiet hover:text-ink'}`}
        >
          {n}
        </button>
      ))}
      {arrow(ChevronRight, '다음 쪽', page + 1)}
    </nav>
  );
}
