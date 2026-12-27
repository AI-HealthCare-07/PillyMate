import { useEffect, useId, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';

/** 앞 카드에서 본 자리. 카드는 돌아가면서 이어지고, 두 장뿐이면 순서대로 왼쪽과 오른쪽에 둬요. */
function sideOf(k, index, n) {
  const d = (k - index + n) % n;
  if (d === 0) return 'front';
  if (n === 2) return k < index ? 'prev' : 'next';
  return d === 1 ? 'next' : d === n - 1 ? 'prev' : 'far';
}

/* 순환 카드 — 카드를 좌우로 끌어서(손가락·펜·마우스) 넘겨요. 40px 넘게 끌면 넘어가요.
   variant="home": 이전·다음 카드가 양옆에 보여요. 탭은 카드 위쪽 바깥(올리브 머리의 빈자리)에 놓이고, 그 높이만큼 머리가 자리를 비워요(tabsRef로 재요).
     above: 탭과 카드 사이에 넣을 안내.
   variant="guide": 뒤 카드가 아래로 겹쳐 보여요(시안 B1 v5와 같은 값: 11px·0.95배씩, 뒤로 넣기 0.5초, 올라오기 0.32초). */
export function StackCarousel({ items, label, itemLabel, initialIndex = 0, renderHeading, onSave, variant = 'home', tabsRef, above }) {
  const guide = variant === 'guide';
  const n = items.length;
  const [cur, setCur] = useState(initialIndex);
  const [fly, setFly] = useState(null);
  const [saving, setSaving] = useState(false);
  const lock = useRef(false);
  const timer = useRef(null);
  const drag = useRef(null); // 끄는 중인 포인터 { id, x, y, dx, on }
  const dragged = useRef(false); // 방금 끌었으면 손을 뗀 자리의 버튼이 눌리지 않게 해요
  const swapped = useRef(false); // 방금 카드가 바뀌었으면 연달아 누른 손가락이 새 카드의 '먹였어요'를 누르지 않게 해요
  const swapTimer = useRef(null);
  const tapped = useRef(false); // 마지막으로 누른 곳이 카드인지. 탭이나 화살표로 고른 뒤에는 막지 않아요
  const section = useRef(null);
  const stack = useRef(null);
  const uid = useId();
  useEffect(() => () => { clearTimeout(timer.current); clearTimeout(swapTimer.current); }, []);
  if (!n) return null;
  const index = ((cur % n) + n) % n;
  const reduce = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
  const busy = saving || Boolean(fly);
  // 홈에서 카드가 둘이면 한쪽은 비어 있어요. 비어 있는 쪽으로는 넘기지 않아요(카드가 손과 반대쪽에서 나와요).
  const canGo = (dir) => guide || n > 2 || (dir === 1 ? index === 0 : index === 1);
  const tabClass = guide
    ? 'flex min-h-11 min-w-0 max-w-full flex-wrap items-center justify-center gap-x-1.5 gap-y-1 rounded-lg px-3 py-2 text-14 font-semibold'
    : 'relative flex min-h-12 min-w-0 flex-col items-center gap-0.5 rounded-[14px] py-0.5';

  // 다음은 앞 카드를 뒤로 보내고, 이전은 뒤 카드를 앞으로 꺼내요. 탭은 바로 바꿔요.
  // from: 끌어서 넘겼을 때 카드를 놓은 자리(px). 그 자리에서 이어서 넘어가요.
  const go = (to, dir = 0, afterSave = false, from = 0) => {
    if (n < 2 || fly || (lock.current && !afterSave)) return false;
    const next = ((to % n) + n) % n;
    if (next === index) return false;
    if (guide) stack.current?.style.setProperty('--hs-drag', `${from}px`);
    if (guide && dir && !reduce) setFly({ key: items[dir === 1 ? index : next].key, dir });
    else setFly(null);
    setCur(next);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setFly(null), 550);
    return true;
  };
  /** 카드가 손가락 밑에서 바뀐 뒤 잠깐(0.4초) 이어서 누른 click을 막아요. 두 번 누르면 다음 약까지 저장되던 문제예요. */
  const holdClicks = () => {
    swapped.current = true;
    clearTimeout(swapTimer.current);
    swapTimer.current = setTimeout(() => { swapped.current = false; }, 400);
  };
  const save = async (value, advance = false) => {
    if (!onSave || lock.current || fly) return false;
    lock.current = true;
    setSaving(true);
    try {
      const ok = await onSave(value);
      if (ok === true && advance && go(index + 1, 1, true)) holdClicks();
      return ok;
    } finally {
      lock.current = false;
      setSaving(false);
    }
  };
  /** 옆에 보이는 카드를 누르면 그 카드로 넘어가요. 옆 카드는 inert라 누른 자리로 찾아요.
   * click에서만 불러요. 터치는 pointerup 뒤에 click이 와서, 먼저 넘기면 앞으로 나온 카드의 '먹였어요'가 눌려요. */
  const pickSide = (e) => {
    const front = stack.current.firstElementChild.getBoundingClientRect();
    const side = e.clientX < front.left ? 'prev' : e.clientX > front.right ? 'next' : null;
    const to = side ? items.findIndex((_, k) => sideOf(k, index, n) === side) : -1;
    if (to >= 0 && go(to)) holdClicks();
  };

  // 가로로 끌기 시작했을 때만 카드가 따라와요. 세로로 움직이면 스크롤·글자 선택에 맡겨요.
  const dragStart = (e) => {
    dragged.current = false;
    drag.current = n > 1 && e.isPrimary && e.button === 0 && !busy ? { id: e.pointerId, x: e.clientX, y: e.clientY, dx: 0, on: false } : null;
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
      dragged.current = true;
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
    // 손을 뗀 자리의 click만 막아요. click이 따라오지 않는 터치에서 다음 키보드 입력까지 막지 않게 곧 풀어요.
    setTimeout(() => { dragged.current = false; }, e.type === 'pointerup' ? 100 : 0);
    if (!guide) stack.current.style.setProperty('--hs-drag', '0px');
    if (e.type !== 'pointerup' || Math.abs(s.dx) <= 40) return;
    const dir = s.dx < 0 ? 1 : -1;
    if (!canGo(dir)) return;
    if (!go(index + dir, dir, false, s.dx) || !guide) return;
    // 긴 설명을 읽다가 넘겼을 때 새 카드의 처음이 가려졌으면 위로 올려요.
    requestAnimationFrame(() => {
      if (!section.current || !stack.current) return;
      const top = parseFloat(getComputedStyle(section.current).scrollMarginTop);
      if (stack.current.getBoundingClientRect().top < top) {
        section.current.scrollIntoView({ block: 'start', behavior: reduce ? 'instant' : 'smooth' });
      }
    });
  };

  const arrow = (to, dir, name, Icon, place) => (
    <button type="button" aria-label={`${name} ${itemLabel}`} aria-disabled={busy || !canGo(dir)} onClick={() => { tapped.current = false; if (canGo(dir)) go(to, dir); }}
      className={`absolute top-1/2 z-[3] hidden size-12 -translate-y-1/2 items-center justify-center rounded-full border border-line bg-surface text-ink shadow-lift lg:flex ${canGo(dir) ? 'hover:bg-paper' : 'opacity-40'} ${place}`}>
      <Icon size={20} aria-hidden />
    </button>
  );
  const tabList = (
    <div ref={tabsRef} className={guide
      ? 'flex flex-wrap gap-1.5'
      : 'absolute bottom-full left-0 right-0 mb-1.5 grid text-on-brand lg:mb-4 xl:left-[var(--tabs-left,0px)] xl:mb-11'}
      data-tone={guide ? undefined : 'brand'} role="tablist" aria-label={itemLabel}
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
      {/* 먹는 때를 잇는 선 — 첫 동그라미 가운데에서 마지막 동그라미 가운데까지 */}
      {!guide && n > 1 && <span aria-hidden className="absolute top-[13px] h-0.5 bg-on-brand/30" style={{ left: `${50 / n}%`, right: `${50 / n}%` }} />}
      {items.map((item, i) => {
        const on = i === index;
        const look = guide
          ? on ? item.strong ? 'bg-brand text-on-brand ring-2 ring-inset ring-brand-active' : 'bg-surface ring-2 ring-inset ring-brand' : 'bg-sunk/70'
          : on && !item.strong ? 'bg-on-brand/[0.14]' : '';
        return (
          <button key={item.key} type="button" role="tab" id={`${uid}-tab-${i}`} aria-controls={`${uid}-panel-${i}`} tabIndex={on ? 0 : -1}
            aria-selected={on} aria-label={item.label} onClick={() => { tapped.current = false; go(i); }}
            className={`${tabClass} transition-colors ${look}`}>
            {/* tab이 함수면 선택 여부를 넘겨요 — strong(지금 먹일 때) 탭이 선택되면 글자색을 밝게 바꿔요. */}
            {typeof item.tab === 'function' ? item.tab({ on }) : item.tab}
          </button>
        );
      })}
    </div>
  );
  const cardProps = (item, k) => ({
    id: `${uid}-panel-${k}`,
    role: 'tabpanel',
    'aria-labelledby': `${uid}-tab-${k}`,
    inert: k !== index ? '' : undefined,
  });

  return (
    <section ref={section} aria-label={label} aria-roledescription="carousel"
      className={guide
        ? '-mx-4 -my-3 flex min-w-0 scroll-mt-[var(--guide-top,57px)] flex-col gap-3 overflow-clip px-4 [overflow-clip-margin:16px] py-3 lg:scroll-mt-16'
        : 'relative flex min-w-0 flex-col gap-3.5'}>
      {renderHeading && (guide ? <div className="flex items-center gap-2">{renderHeading(index)}</div> : renderHeading(index))}
      {tabList}
      {above}

      <div className={guide ? undefined : 'relative -mx-5 sm:-mx-16 lg:mx-0'}>
        <div
          ref={stack}
          className={guide ? 'hs-drag' : 'hs-drag select-none'}
          style={{ touchAction: 'pan-y', paddingBottom: guide ? Math.min(n - 1, 3) * 11 + 1 : undefined }}
          onPointerDown={dragStart}
          onPointerMove={dragMove}
          onPointerUp={dragEnd}
          onPointerCancel={dragEnd}
          onDragStart={(e) => e.preventDefault()}
          onClickCapture={guide ? undefined : (e) => {
            const again = swapped.current && tapped.current && e.detail > 0;
            tapped.current = e.detail > 0;
            if (!dragged.current && !again) return;
            dragged.current = false;
            e.stopPropagation();
            e.preventDefault();
          }}
          onClick={guide ? undefined : (e) => {
            // detail이 0이면 키보드나 화면 읽기 프로그램이 누른 거라 누른 자리가 없어요.
            if (e.detail > 0 && !busy && !e.target.closest('button, a')) pickSide(e);
          }}
        >
          <div className={guide ? 'relative hs-tall' : 'hs-peek'} data-count={guide ? n : undefined}>
            {items.map((item, k) => {
              if (!guide) {
                return (
                  <div key={item.key} className="hs-slot" data-side={sideOf(k, index, n)} {...cardProps(item, k)} aria-hidden={k !== index || undefined}>
                    {item.renderCard({ save, busy })}
                  </div>
                );
              }
              const d = (k - index + n) % n;
              const anim = fly && fly.key === item.key ? (fly.dir === 1 ? 'tuck' : 'untuck') : '';
              return (
                <div key={item.key} className={`hs-card ${anim}`} data-pos={d < 4 ? String(d) : 'far'} {...cardProps(item, k)}
                  onAnimationEnd={(e) => { if (e.target === e.currentTarget) setFly(null); }}>
                  {item.renderCard({ save, busy })}
                </div>
              );
            })}
          </div>
        </div>
        {!guide && n > 1 && (
          <>
            {arrow(index - 1, -1, '이전', ChevronLeft, 'left-0')}
            {arrow(index + 1, 1, '다음', ChevronRight, 'right-0')}
          </>
        )}
      </div>

      {(guide || n > 1) && (
        <div className="-mt-1.5 flex justify-center gap-1.5" aria-hidden>
          {items.map((item, i) => (
            <i key={item.key} className={`block h-1.5 rounded-full transition-all ${i === index ? 'w-[18px] bg-brand' : 'w-1.5 bg-line'}`} />
          ))}
        </div>
      )}
    </section>
  );
}
