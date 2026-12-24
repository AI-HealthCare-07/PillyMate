import { useLayoutEffect, useRef, useState } from 'react';

const GAP = 10;
const MARGIN = 12;
const MIN_HEIGHT = 160;
// 날짜 칸을 다 보이게 두면 이만큼도 안 남는 낮은 화면에서는 막대 위에 띄워요.
const ROOMY_HEIGHT = 320;
const PAGE_RATIO = 2 / 3;
const MAX_WIDTH = 440;
const TAIL_INSET = 30;

/**
 * 날짜 칸과 달력의 상대 위치로 팝오버 자리를 정해요(본문과 함께 스크롤돼요).
 * 높이는 내용만큼, 최대 페이지 높이의 2/3. 위아래 중 바로 들어가는 쪽에 띄우고,
 * 어느 쪽도 모자라면 덜 움직여도 되는 쪽에 띄운 뒤 날짜와 팝오버가 함께 보이게 본문을 스크롤해요.
 */
export function useDayPopoverPosition(rootRef, cellRefs, popoverRef, date, cellTopHeight) {
  const [position, setPosition] = useState(null);
  const place = useRef(null);

  useLayoutEffect(() => {
    const root = rootRef.current;
    const cell = cellRefs.current.get(date);
    if (!cell) return undefined;
    // 틀이 고정된 화면은 본문 영역이, 문서가 스크롤되는 화면은 창이 스크롤돼요.
    const scroller = root.closest('[data-app-scroll]');
    const header = scroller ? scroller.querySelector(':scope > header') : document.querySelector('[data-app-header]');
    const footer = scroller ? null : document.querySelector('[data-app-footer]');
    // 팝오버를 둘 수 있는 화면 범위. 문서 스크롤에서는 아래 탭 바 위까지예요(데스크톱은 탭 바가 없어 창 끝까지).
    const viewportOf = () => scroller?.getBoundingClientRect()
      ?? { top: 0, bottom: footer?.offsetHeight ? footer.getBoundingClientRect().top : window.innerHeight };
    const scrolled = () => scroller?.scrollTop ?? window.scrollY;
    let side = null; // 한 번 정한 쪽은 열려 있는 동안 바꾸지 않아요.

    const measure = () => {
      const viewport = viewportOf();
      const top = header ? Math.max(viewport.top, header.getBoundingClientRect().bottom) : viewport.top;
      const { bottom } = viewport;
      const rootBox = root.getBoundingClientRect();
      const cellBox = cell.getBoundingClientRect();

      // 날짜 칸을 화면에 둔 채 쓸 수 있는 높이
      const roomBeside = (height) => bottom - top - height - GAP - 2 * MARGIN;
      const compact = roomBeside(cellBox.height) < ROOMY_HEIGHT;
      const cellHeight = compact ? cellTopHeight : cellBox.height;
      const maxHeight = Math.max(MIN_HEIGHT, Math.min(window.innerHeight * PAGE_RATIO, roomBeside(cellHeight)));

      const inset = rootBox.width < 420 ? 0 : MARGIN;
      const width = Math.min(rootBox.width - 2 * inset, MAX_WIDTH);
      const center = cellBox.left + cellBox.width / 2 - rootBox.left;
      const left = Math.max(inset, Math.min(center - width / 2, rootBox.width - inset - width));
      const tailLeft = Math.max(TAIL_INSET, Math.min(center - left, width - TAIL_INSET));
      const anchorBottom = cellBox.top + cellHeight;

      // 첫 번째는 폭·최대 높이만 정해 그리고, 실제 높이를 잰 두 번째에 위아래를 정해요(둘 다 화면에 그려지기 전).
      const popover = popoverRef.current;
      let scrollBy = 0;
      if (!side && popover) {
        const height = Math.min(popover.offsetHeight, maxHeight);
        const lackBelow = anchorBottom + GAP + height + MARGIN - bottom;
        const lackAbove = top + MARGIN + height + GAP - cellBox.top;
        const above = lackBelow > 0
          && (lackAbove <= 0 || (lackAbove <= scrolled() && lackAbove < lackBelow));
        side = above ? 'above' : 'below';
        scrollBy = above ? -Math.max(0, lackAbove) : Math.max(0, lackBelow);
      }

      const below = side !== 'above';
      const next = {
        ready: side !== null,
        scrollBy,
        below,
        offset: below ? anchorBottom - rootBox.top + GAP : rootBox.bottom - cellBox.top + GAP,
        maxHeight,
        width,
        left,
        tailLeft,
      };
      setPosition((last) => {
        const same = last && Object.keys(next).every((key) => key === 'scrollBy' || last[key] === next[key]);
        return same ? last : next;
      });
    };

    place.current = { measure, scroller: scroller ?? window };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(root);
    observer.observe(scroller ?? document.body);
    observer.observe(cell);
    if (header) observer.observe(header);
    window.addEventListener('resize', measure);
    return () => {
      observer.disconnect();
      window.removeEventListener('resize', measure);
    };
  }, [rootRef, cellRefs, popoverRef, date, cellTopHeight]);

  useLayoutEffect(() => {
    if (!position) return;
    const { measure, scroller } = place.current;
    if (!position.ready) measure();
    else if (position.scrollBy) {
      const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
      scroller.scrollBy({ top: position.scrollBy, behavior: reduce ? 'instant' : 'smooth' });
    }
  }, [position]);

  return position;
}
