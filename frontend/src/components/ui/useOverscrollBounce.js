import { useEffect } from 'react';

const MAX = 24; // 최대로 밀리는 거리(px) — 16~28px 사이
const SOFT = 90; // 당긴 거리가 이만큼일 때 MAX의 절반쯤 움직여요(당길수록 덜 움직이는 고무줄 느낌)
const BACK_MS = 260; // 손을 뗀 뒤 제자리로 돌아오는 시간(ms) — 200~300ms 사이
const WHEEL_SOFT = 280; // 휠: 끝에서 더 굴린 양이 이만큼일 때 MAX의 절반(휠 한 칸 ≈ 100px → 약 6px)
const WHEEL_STEP_MS = 120; // 휠: 한 번 굴릴 때마다 목표 위치로 부드럽게 따라가는 시간
const WHEEL_IDLE_MS = 140; // 휠: 이 시간 동안 입력이 없으면 '멈춤'으로 보고 제자리로 돌려놔요
const LINE_PX = 16; // deltaMode가 줄 단위(Firefox 등)일 때 한 줄 높이

/**
 * 스크롤 끝 탄성 보완 효과(rubber band).
 *
 * 언제 켜지나: 스크롤 맨 위·맨 아래에서 더 스크롤할 때(터치, 마우스 휠, 트랙패드), 기본 탄성 효과가 없는 브라우저에서만.
 * - iOS·iPadOS Safari(WebKit)는 스크롤 영역마다 기본 탄성 효과가 있어서 그대로 둬요.
 *   WebKit 여부는 기기 이름(UA)이 아니라 기능(-webkit-touch-callout 지원)으로 판단해요.
 *   PC Chrome의 모바일 에뮬레이션은 UA를 아이폰·안드로이드로 바꿔도 이 기능이 없어서 보완 효과가 켜져요.
 * - 그 밖의 터치 브라우저(안드로이드 Chrome 등)에서는 기본 효과(늘어나기·빛 번짐) 대신 이 효과를 써요.
 *   두 효과가 겹치지 않도록 이때만 스크롤 영역의 overscroll-behavior를 none으로 바꿔요.
 * - 마우스 휠·트랙패드: 끝에 닿은 뒤 같은 방향으로 더 굴린 양만큼 살짝 밀리고, 입력이 멈추면(140ms) 돌아와요.
 *   일반 스크롤 구간과 반대 방향 휠은 브라우저 스크롤 그대로예요. Ctrl+휠·트랙패드 확대(ctrlKey)는 건드리지 않아요.
 *   macOS Safari는 휠·트랙패드에도 기본 탄성이 있어서 휠 효과를 켜지 않아요.
 * - 터치 중에는 휠 효과를, 휠 효과 중에 터치가 시작되면 휠 효과를 멈춰서 두 효과가 겹치지 않아요.
 * - 움직임 줄이기 설정을 켠 사용자에게는 적용하지 않아요.
 *
 * 무엇이 움직이나: content(본문)만 transform으로 살짝 밀었다가 돌려놔요.
 * 위 NavBar·아래 탭 바는 본문 밖이라 움직이지 않고, 스크롤 길이·콘텐츠 높이는 바뀌지 않아요.
 * 콘텐츠가 화면보다 짧으면(스크롤할 게 없으면) 아무것도 하지 않아요.
 * 이벤트는 passive로만 듣고 기본 동작을 막지 않아서, 일반 스크롤·관성·버튼·입력은 그대로예요.
 */
export function useOverscrollBounce(scrollerRef, contentRef) {
  useEffect(() => {
    const scroller = scrollerRef.current;
    const content = contentRef.current;
    if (!scroller || !content || hasNativeBounce()) return undefined;
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)');

    let startX = 0;
    let startY = 0;
    let lastY = 0;
    let edgeY = null; // 끝에 닿은 순간의 손가락 위치
    let edge = 0; // 1: 맨 위에서 아래로 당김, -1: 맨 아래에서 위로 밀어 올림
    let tracking = false;
    let offset = 0;
    let timer = null;
    let restoredBehavior = null;
    // 휠 상태 — 끝에서 더 굴린 양, 방향(1: 맨 위, -1: 맨 아래, 0: 효과 없음), 멈춤 감지 타이머
    let wheelPull = 0;
    let wheelEdge = 0;
    let wheelIdle = null;
    const wheelEnabled = !hasNativeWheelBounce();

    const setOffset = (px, animate) => {
      offset = px;
      content.style.transition = animate ? `transform ${BACK_MS}ms cubic-bezier(0.2, 0.8, 0.2, 1)` : 'none';
      content.style.transform = px ? `translate3d(0, ${px}px, 0)` : '';
    };
    const release = () => {
      tracking = false;
      edgeY = null;
      edge = 0;
      if (!offset) return;
      setOffset(0, true);
      clearTimeout(timer);
      // 돌아온 뒤에는 transform을 완전히 지워서, 본문 안 고정(fixed) 요소·sticky 위치에 영향이 없게 해요.
      timer = setTimeout(() => {
        content.style.transition = '';
        content.style.transform = '';
      }, BACK_MS + 20);
    };

    // 터치·휠 공통 조건 — 움직임 줄이기, 스크롤할 게 없음, 모달이 열려 스크롤이 잠김, 모달·팝오버 안
    const scrollable = (target) => {
      if (reduce?.matches) return false;
      if (scroller.scrollHeight <= scroller.clientHeight + 1) return false;
      if (getComputedStyle(scroller).overflowY === 'hidden') return false;
      return !target.closest?.('[role="dialog"], [role="alertdialog"]');
    };
    // 터치는 입력칸 위에서 시작한 경우도 빼요(글자 선택·커서 이동과 겹치지 않게).
    const canBounce = (target) => scrollable(target) && !target.closest?.('input, textarea, select');

    /** 지금 화면에 보이는 이동 거리(돌아오는 중이면 중간 값) */
    const visualOffset = () => {
      try {
        return new DOMMatrix(getComputedStyle(content).transform).m42 || 0;
      } catch {
        return offset;
      }
    };
    const endWheel = () => {
      clearTimeout(wheelIdle);
      wheelIdle = null;
      wheelEdge = 0;
      wheelPull = 0;
      release();
    };
    const onWheel = (e) => {
      // 확대·축소(Ctrl+휠, 트랙패드 핀치)와 터치 중에는 손대지 않아요.
      if (e.ctrlKey || tracking || !wheelEnabled) return;
      const unit = e.deltaMode === 1 ? LINE_PX : e.deltaMode === 2 ? scroller.clientHeight : 1;
      const dy = e.deltaY * unit;
      const dx = e.deltaX * unit;
      // 가로 스크롤이나 움직임 없는 입력은 그대로 둬요.
      if (!dy || Math.abs(dx) > Math.abs(dy)) return;
      if (!scrollable(e.target)) {
        if (wheelEdge) endWheel();
        return;
      }
      const max = scroller.scrollHeight - scroller.clientHeight;
      const edge = dy < 0 && scroller.scrollTop <= 0 ? 1 : dy > 0 && scroller.scrollTop >= max - 1 ? -1 : 0;
      if (!edge || (wheelEdge && edge !== wheelEdge)) {
        // 일반 스크롤 구간이거나 방향을 바꿨으면 브라우저 스크롤 그대로 — 밀려 있던 본문은 부드럽게 돌아와요.
        if (wheelEdge) endWheel();
        return;
      }
      if (!wheelEdge) {
        // 돌아오는 중에 다시 굴리면 지금 보이는 위치에서 이어서 밀려요(뚝 끊기거나 튀지 않게).
        clearTimeout(timer);
        const now = Math.min(Math.abs(visualOffset()), MAX - 1);
        wheelPull = now > 0 ? (WHEEL_SOFT * now) / (MAX - now) : 0;
        wheelEdge = edge;
      }
      wheelPull += Math.abs(dy);
      offset = edge * MAX * (wheelPull / (wheelPull + WHEEL_SOFT));
      // 휠은 한 칸씩 끊겨 들어와서, 매번 짧게 따라가도록 해 계단처럼 보이지 않게 해요. 계속 굴려도 MAX에 점점 가까워질 뿐 넘지 않아요.
      content.style.transition = `transform ${WHEEL_STEP_MS}ms ease-out`;
      content.style.transform = `translate3d(0, ${offset}px, 0)`;
      clearTimeout(wheelIdle);
      wheelIdle = setTimeout(endWheel, WHEEL_IDLE_MS);
    };

    const onStart = (e) => {
      if (e.touches.length !== 1 || !canBounce(e.target)) {
        tracking = false;
        return;
      }
      // 보완 효과를 쓰는 환경에서는 기본 효과(안드로이드 늘어나기)가 겹치지 않게 꺼 둬요.
      if (restoredBehavior === null) {
        restoredBehavior = scroller.style.overscrollBehaviorY;
        scroller.style.overscrollBehaviorY = 'none';
      }
      clearTimeout(timer);
      // 휠 효과 중에 터치가 시작되면 휠 효과는 여기서 멈추고 터치가 이어받아요.
      if (wheelEdge) {
        clearTimeout(wheelIdle);
        wheelIdle = null;
        wheelEdge = 0;
        wheelPull = 0;
      }
      tracking = true;
      startX = e.touches[0].clientX;
      startY = lastY = e.touches[0].clientY;
      edgeY = null;
      edge = 0;
      if (offset) setOffset(offset, false);
    };

    const onMove = (e) => {
      if (!tracking) return;
      const { clientX, clientY } = e.touches[0];
      // 가로로 미는 동작이면 손대지 않아요.
      if (edgeY === null && Math.abs(clientX - startX) > Math.abs(clientY - startY) + 4) {
        tracking = false;
        return;
      }
      const max = scroller.scrollHeight - scroller.clientHeight;
      const top = scroller.scrollTop <= 0;
      const bottom = scroller.scrollTop >= max - 1;
      const down = clientY > lastY; // 손가락이 아래로 = 위쪽 끝을 당김
      lastY = clientY;
      if (edgeY === null) {
        if ((top && down) || (bottom && !down)) {
          edgeY = clientY;
          edge = top && down ? 1 : -1;
        }
        return;
      }
      const pulled = (clientY - edgeY) * edge;
      if (pulled <= 0) {
        // 반대로 돌아오면 다시 일반 스크롤로
        if (offset) setOffset(0, false);
        edgeY = null;
        edge = 0;
        return;
      }
      setOffset(edge * MAX * (pulled / (pulled + SOFT)), false);
    };

    scroller.addEventListener('touchstart', onStart, { passive: true });
    scroller.addEventListener('touchmove', onMove, { passive: true });
    scroller.addEventListener('touchend', release, { passive: true });
    scroller.addEventListener('touchcancel', release, { passive: true });
    // passive: 기본 스크롤을 막지 않아요(끝에서는 어차피 더 스크롤되지 않아요).
    scroller.addEventListener('wheel', onWheel, { passive: true });
    return () => {
      scroller.removeEventListener('wheel', onWheel);
      clearTimeout(wheelIdle);
      scroller.removeEventListener('touchstart', onStart);
      scroller.removeEventListener('touchmove', onMove);
      scroller.removeEventListener('touchend', release);
      scroller.removeEventListener('touchcancel', release);
      clearTimeout(timer);
      content.style.transition = '';
      content.style.transform = '';
      if (restoredBehavior !== null) scroller.style.overscrollBehaviorY = restoredBehavior;
    };
  }, [scrollerRef, contentRef]);
}

/** macOS Safari처럼 휠·트랙패드에도 기본 탄성이 있는 브라우저인지 — WebKit 전용 글꼴 키워드 지원으로 판단 */
function hasNativeWheelBounce() {
  try {
    return CSS.supports('font', '-apple-system-body');
  } catch {
    return false;
  }
}

/** 스크롤 영역마다 기본 탄성 효과가 있는 브라우저(iOS·iPadOS Safari 등 WebKit 엔진)인지 — UA가 아닌 기능으로 판단 */
function hasNativeBounce() {
  try {
    return CSS.supports('-webkit-touch-callout', 'none');
  } catch {
    return false;
  }
}
