import { useEffect, useId, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';

/* 순환 스택 — 시안 B1 v5와 같은 값(11px·0.95배씩, 뒤로 넣기 0.5초, 올라오기 0.32초, 스와이프 40px).
   variant="guide"는 이전·다음 버튼 없이 카드를 좌우로 끌어서(손가락·펜·마우스) 넘겨요. */
export function StackCarousel({ items, label, itemLabel, initialIndex = 0, renderHeading, onSave, variant = 'home' }) {
  const guide = variant === 'guide';
  const n = items.length;
  const [cur, setCur] = useState(initialIndex);
  const [fly, setFly] = useState(null);
  const [saving, setSaving] = useState(false);
  const lock = useRef(false);
  const timer = useRef(null);
  const x0 = useRef(null);
  const drag = useRef(null); // guide에서 끄는 중인 포인터 { id, x, y, dx, on }
  const section = useRef(null);
  const stack = useRef(null);
  const uid = useId();
  useEffect(() => () => clearTimeout(timer.current), []);
  if (!n) return null;
  const index = ((cur % n) + n) % n;
  const reduce = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
  const busy = saving || Boolean(fly);
  const tabClass = guide
    ? 'flex min-h-11 min-w-0 max-w-full flex-wrap items-center justify-center gap-x-1.5 gap-y-1 rounded-lg px-3 py-2 text-14 font-semibold'
    : 'flex flex-col items-center gap-0.5 rounded-lg px-1 py-2';

  // 다음은 앞 카드를 뒤로 보내고, 이전은 뒤 카드를 앞으로 꺼내요. 탭은 바로 바꿔요.
  // from: 끌어서 넘겼을 때 카드를 놓은 자리(px). 그 자리에서 이어서 넘어가요.
  const go = (to, dir = 0, afterSave = false, from = 0) => {
    if (n < 2 || fly || (lock.current && !afterSave)) return false;
    const next = ((to % n) + n) % n;
    if (next === index) return false;
    if (guide) stack.current?.style.setProperty('--hs-drag', `${from}px`);
    if (dir && !reduce) setFly({ key: items[dir === 1 ? index : next].key, dir });
    else setFly(null);
    setCur(next);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setFly(null), 550);
    return true;
  };
  const save = async (value, advance = false) => {
    if (!onSave || lock.current || fly) return false;
    lock.current = true;
    setSaving(true);
    try {
      const ok = await onSave(value);
      if (ok === true && advance) go(index + 1, 1, true);
      return ok;
    } finally {
      lock.current = false;
      setSaving(false);
    }
  };
  const swipe = (e) => {
    if (x0.current === null) return;
    const dx = e.clientX - x0.current;
    x0.current = null;
    if (Math.abs(dx) <= 40) return;
    const dir = dx < 0 ? 1 : -1;
    go(index + dir, dir);
  };

  // guide — 가로로 끌기 시작했을 때만 카드가 따라와요. 세로로 움직이면 스크롤·글자 선택에 맡겨요.
  const dragStart = (e) => {
    drag.current = e.isPrimary && e.button === 0 && !busy ? { id: e.pointerId, x: e.clientX, y: e.clientY, dx: 0, on: false } : null;
  };
  const dragMove = (e) => {
    const s = drag.current;
    if (!s || s.id !== e.pointerId) return;
    s.dx = e.clientX - s.x;
    if (!s.on) {
      const dx = Math.abs(s.dx);
      const dy = Math.abs(e.clientY - s.y);
      if (Math.max(dx, dy) < 8) return;
      if (dx <= dy) { drag.current = null; return; }
      s.on = true;
      stack.current.setPointerCapture(e.pointerId);
      stack.current.dataset.drag = '';
      window.getSelection()?.removeAllRanges();
    }
    stack.current.style.setProperty('--hs-drag', `${s.dx}px`);
  };
  const dragEnd = (e) => {
    const s = drag.current;
    if (!s || s.id !== e.pointerId) return;
    drag.current = null;
    if (!s.on) return;
    delete stack.current.dataset.drag;
    if (e.type !== 'pointerup' || Math.abs(s.dx) <= 40) return;
    const dir = s.dx < 0 ? 1 : -1;
    if (!go(index + dir, dir, false, s.dx)) return;
    // 긴 설명을 읽다가 넘겼을 때 새 카드의 처음이 가려졌으면 위로 올려요.
    requestAnimationFrame(() => {
      if (!section.current || !stack.current) return;
      const top = parseFloat(getComputedStyle(section.current).scrollMarginTop);
      if (stack.current.getBoundingClientRect().top < top) {
        section.current.scrollIntoView({ block: 'start', behavior: reduce ? 'instant' : 'smooth' });
      }
    });
  };

  return (
    <section ref={section} aria-label={label} aria-roledescription="carousel"
      className={guide
        ? '-mx-4 -my-3 flex min-w-0 scroll-mt-[var(--guide-top,57px)] flex-col gap-3 overflow-clip px-4 [overflow-clip-margin:16px] py-3 lg:scroll-mt-16'
        : '-mx-4 -mb-4 -mt-3 flex min-w-0 flex-col gap-3 overflow-clip px-4 [overflow-clip-margin:16px] pb-4 pt-3'}>
      <div className="flex items-center gap-2">
        {renderHeading(index)}
        {!guide && (
          <>
            <button type="button" aria-label={`이전 ${itemLabel}`} aria-disabled={n < 2 || busy} onClick={() => go(index - 1, -1)}
              className="flex size-11 items-center justify-center rounded-full bg-surface text-ink ring-1 ring-inset ring-line"><ChevronLeft size={20} aria-hidden /></button>
            <button type="button" aria-label={`다음 ${itemLabel}`} aria-disabled={n < 2 || busy} onClick={() => go(index + 1, 1)}
              className="flex size-11 items-center justify-center rounded-full bg-surface text-ink ring-1 ring-inset ring-line"><ChevronRight size={20} aria-hidden /></button>
          </>
        )}
      </div>

      <div className={guide ? 'flex flex-wrap gap-1.5' : 'grid gap-1.5'} role="tablist" aria-label={itemLabel}
        style={guide ? undefined : { gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))` }}
        onKeyDown={(e) => {
          const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
          if (!step) return;
          e.preventDefault();
          if (lock.current || fly) return;
          const to = (index + step + n) % n;
          go(to, step);
          requestAnimationFrame(() => document.getElementById(`${uid}-tab-${to}`)?.focus());
        }}>
        {items.map((item, i) => {
          const on = i === index;
          return (
            <button key={item.key} type="button" role="tab" id={`${uid}-tab-${i}`} aria-controls={`${uid}-panel-${i}`} tabIndex={on ? 0 : -1}
              aria-selected={on} aria-label={item.label} onClick={() => go(i)}
              className={`${tabClass} transition-colors ${on
                ? item.strong ? 'bg-brand text-on-brand ring-2 ring-inset ring-brand-active' : 'bg-surface ring-2 ring-inset ring-brand'
                : guide ? 'bg-sunk/70' : 'bg-surface ring-1 ring-inset ring-line'}`}>
              {/* tab이 함수면 선택 여부를 넘겨요 — strong(진한 녹색 카드) 탭이 선택되면 글자색을 밝게 바꿔요. */}
              {typeof item.tab === 'function' ? item.tab({ on }) : item.tab}
            </button>
          );
        })}
      </div>

      <div
        ref={stack}
        className={guide ? 'hs-drag' : 'select-none'}
        style={{ touchAction: 'pan-y', paddingBottom: Math.min(n - 1, 3) * 11 + 1 }}
        {...(guide
          ? { onPointerDown: dragStart, onPointerMove: dragMove, onPointerUp: dragEnd, onPointerCancel: dragEnd, onDragStart: (e) => e.preventDefault() }
          : { onPointerDown: (e) => { x0.current = e.clientX; }, onPointerUp: swipe, onPointerCancel: () => { x0.current = null; } })}
      >
        <div className={guide ? 'relative hs-tall' : 'relative'} data-count={guide ? n : undefined}>
          {items.map((item, k) => {
            const d = (k - index + n) % n;
            const anim = fly && fly.key === item.key ? (fly.dir === 1 ? 'tuck' : 'untuck') : '';
            return (
              <div key={item.key} className={`hs-card ${anim}`} data-pos={d < 4 ? String(d) : 'far'}
                id={`${uid}-panel-${k}`} role="tabpanel" aria-labelledby={`${uid}-tab-${k}`}
                inert={d !== 0 ? '' : undefined}
                onAnimationEnd={(e) => { if (e.target === e.currentTarget) setFly(null); }}>
                {item.renderCard({ save, busy })}
              </div>
            );
          })}
        </div>
      </div>

      <div className="-mt-1.5 flex justify-center gap-1.5" aria-hidden>
        {items.map((item, i) => (
          <i key={item.key} className={`block h-1.5 rounded-full transition-all ${i === index ? 'w-[18px] bg-brand' : 'w-1.5 bg-line'}`} />
        ))}
      </div>
    </section>
  );
}
