import { useLayoutEffect, useRef, useState } from 'react';
import { ChevronLeft } from 'lucide-react';
import { useOverscrollBounce } from './useOverscrollBounce.js';
import { IconButton } from './Button.jsx';
import { NavBar, TABS } from './NavBar.jsx';

export { TABS };

/** 화면 머리 — 모바일: 높이 60, 제목 22 Bold(뒤로가기 있으면 18). 데스크톱: 위 여백을 두고 제목 26 */
export function Header({ title, onBack, right, className = '' }) {
  return (
    <header className={`flex min-h-[60px] items-center gap-1 py-2 pr-3 ${onBack ? 'pl-1' : 'pl-5'} lg:min-h-0 lg:gap-2 lg:px-0 lg:pb-2 lg:pt-8 ${className}`}>
      {onBack && <IconButton icon={ChevronLeft} label="뒤로" onClick={onBack} className="lg:-ml-2.5" />}
      <h1 className={`min-w-0 flex-1 truncate font-bold tracking-[-0.02em] ${onBack ? 'text-18 lg:text-24' : 'text-22 lg:text-28'}`}>{title}</h1>
      {right}
    </header>
  );
}

/** 모바일 하단 탭 바 — 칸마다 56px 이상. 지금 화면은 라이트 세이지 알약, 처방 올리기는 브랜드 색 원으로 늘 눈에 띄게 */
export function TabBar({ active, onChange }) {
  return (
    <nav aria-label="주요 메뉴" className="border-t border-line bg-surface pb-[max(6px,env(safe-area-inset-bottom))] pt-1 lg:hidden">
      <ul className="mx-auto flex max-w-[560px]">
        {TABS.map(({ key, label, icon: Icon }) => {
          const on = key === active;
          const center = key === 'upload';
          return (
            <li key={key} className="flex-1">
              <button
                type="button"
                aria-current={on ? 'page' : undefined}
                onClick={() => onChange?.(key)}
                className={`flex min-h-[56px] w-full flex-col items-center justify-center gap-1 text-12 ${on ? 'font-semibold text-brand' : 'font-medium text-muted'}`}
              >
                <span className={`flex items-center justify-center rounded-pill transition-colors ${center ? `-mt-2 size-9 bg-brand text-on-brand ${on ? 'ring-2 ring-brand ring-offset-2 ring-offset-surface' : ''}` : on ? 'h-7 w-12 bg-brand-soft' : 'h-7 w-12'}`}>
                  <Icon size={center ? 20 : 21} strokeWidth={on || center ? 2 : 1.75} aria-hidden />
                </span>
                {label}
              </button>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

const WIDTHS = {
  form: 'lg:max-w-form',      // 입력·확인 화면 — 한 단
  reading: 'lg:max-w-reading', // 읽는 화면(가이드, 챗봇)
  record: 'lg:max-w-[840px]',  // 기록 — 탭·달력·목록이 같은 폭
  wide: 'lg:max-w-content',    // 목록·대시보드
};

/** 본문 스크롤 막대가 차지하는 폭(px). 휴대폰처럼 막대가 본문 위에 떠 있으면 0이에요. */
function useScrollbarWidth(scrollRef, contentRef) {
  const [width, setWidth] = useState(0);
  useLayoutEffect(() => {
    const scroller = scrollRef.current;
    const measure = () => setWidth(scroller.offsetWidth - scroller.clientWidth);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(scroller);
    observer.observe(contentRef.current);
    return () => observer.disconnect();
  }, [scrollRef, contentRef]);
  return width;
}

/** 화면 머리 아래 본문 — 두 틀이 같이 써요. */
function PageContent({ contentRef, className = '', width, header, actions, children }) {
  const inner = WIDTHS[width] ?? WIDTHS.form;
  return (
    // 화면에 들어올 때 본문만 은은하게 나타나요(180ms, 움직임 없음). 기다릴 필요 없이 바로 누를 수 있어요.
    <div ref={contentRef} className={`flex w-full flex-1 animate-page flex-col lg:px-10 xl:px-14 ${className}`}>
      <div className={`mx-auto flex w-full max-w-[560px] flex-1 flex-col ${inner}`}>
        {header}
        <main className="flex flex-1 flex-col">{children}</main>
        {actions && ('desktop' in actions ? actions.desktop : actions.mobile) && (
          <div className="hidden lg:sticky lg:bottom-0 lg:z-10 lg:flex lg:justify-end lg:gap-3 lg:border-t lg:border-line lg:bg-paper lg:pb-8 lg:pt-5">{'desktop' in actions ? actions.desktop : actions.mobile}</div>
        )}
      </div>
    </div>
  );
}

/** 모바일 아래 영역 — 주요 버튼과 탭 바. scrollbar: 본문 스크롤 막대 폭만큼 버튼을 안으로 맞춰요. */
function BottomBar({ tab, onTab, actions, actionsBar, showTabs, scrollbar = 0 }) {
  return (
    <>
      {actions && (
        <div className={`px-5 pb-[max(16px,env(safe-area-inset-bottom))] pt-3 ${actionsBar ? 'border-t border-line bg-surface' : ''} ${showTabs ? 'pb-3' : ''}`}>
          {/* 스크롤 막대가 자리를 차지하는 브라우저에서도 본문과 가운데를 맞춰요. */}
          <div style={{ paddingRight: scrollbar }}>
            <div className="mx-auto flex max-w-[520px] flex-col gap-2">{actions.mobile}</div>
          </div>
        </div>
      )}
      {showTabs && <TabBar active={tab} onChange={onTab} />}
    </>
  );
}

/** 요소의 지금 높이(px). 숨겨져 있으면 0이에요. */
function useHeight(ref, present) {
  const [height, setHeight] = useState(0);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const measure = () => setHeight(el.offsetHeight);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [ref, present]);
  return present ? height : 0;
}

/**
 * 화면 틀 — 모든 화면이 같이 써요.
 * 모바일: 위 NavBar(로고·알림·아이 칩) + 본문 + 아래 고정 영역(주요 버튼, 탭 바)
 * 데스크톱에서는 상단 바 아래에 화면별 최대 폭에 맞춰 본문을 가운데 놓아요.
 * width: 'form'(560), 'reading'(720), 'record'(840), 'wide'(1200)
 * actionsBar: false면 모바일 아래 버튼 영역의 흰 바탕과 윗줄을 빼고 버튼만 띄워요.
 * scroll: 'fixed'(기본) · 'document'
 *
 * 'document'(홈, 기록, 가이드, MY): 문서 전체가 스크롤돼요. 그래서 휴대폰 브라우저가 내리면 주소창을 숨기고,
 *   맨 위에서 당기면 브라우저가 새로고침해요. NavBar는 sticky, 아래 탭 바는 fixed로 화면에 붙어 있어요.
 * 'fixed'(입력 화면, Pilly Chat): 아래 FixedShell 설명대로 틀을 화면 높이에 고정해요.
 */
export function AppShell({ scroll = 'fixed', actionsBar = true, showTabs = true, showTopBar = true, width = 'form', ...props }) {
  const Shell = scroll === 'document' ? DocumentShell : FixedShell;
  return <Shell {...props} actionsBar={actionsBar} showTabs={showTabs} showTopBar={showTopBar} width={width} />;
}

function DocumentShell({ tab, onTab, header, actions, actionsBar, showTabs, showTopBar, width, children }) {
  // 아래 영역은 fixed라서, 본문 끝이 가리지 않게 같은 높이의 자리를 둬요.
  // sticky로 두면 달력 팝오버처럼 본문 밖으로 넘치는 것을 따라 내려갔을 때 탭 바가 화면 중간에 남아요.
  const hasFooter = Boolean(actions || showTabs);
  const footerRef = useRef(null);
  const footerHeight = useHeight(footerRef, hasFooter);
  return (
    <div className="app-document flex bg-paper">
      <div className="flex min-w-0 flex-1 flex-col">
        {showTopBar && <NavBar tab={tab} onNavigate={onTab} />}
        {/* 가로로 넘치는 것은 잘라요. clip은 스크롤 영역을 만들지 않아서 안쪽 sticky가 그대로 동작해요. */}
        <PageContent className="overflow-x-clip" width={width} header={header} actions={actions}>{children}</PageContent>
        {hasFooter && (
          <>
            <div aria-hidden className="shrink-0" style={{ height: footerHeight }} />
            <div ref={footerRef} data-app-footer className="fixed inset-x-0 bottom-0 z-30 lg:hidden">
              <BottomBar tab={tab} onTab={onTab} actions={actions} actionsBar={actionsBar} showTabs={showTabs} />
            </div>
          </>
        )}
      </div>
    </div>
  );
}

/**
 * 높이·스크롤: 틀 전체를 실제 화면 높이(.app-viewport, 100dvh)에 고정하고, 가운데 본문 영역만 스크롤해요.
 * 모바일 아래 영역(주요 버튼·탭 바)은 스크롤 영역 밖의 마지막 줄이라 늘 화면 맨 아래에 있고 본문을 가리지 않아요.
 * 스크롤 범위는 본문 높이를 그대로 따라가서, 카드를 펼치고 접거나 항목이 늘고 줄면 함께 바뀌어요.
 * 위 NavBar는 지금처럼 본문과 함께 스크롤 영역 안에서 sticky로 붙어 있어요(화면별 lg:sticky 위치가 그대로 맞아요).
 */
function FixedShell({ tab, onTab, header, actions, actionsBar, showTabs, showTopBar, width, children }) {
  // 스크롤 끝 탄성 — 기본 효과가 없는 터치 브라우저에서만 본문을 살짝 밀었다 돌려놔요(useOverscrollBounce.js).
  const scrollRef = useRef(null);
  const contentRef = useRef(null);
  useOverscrollBounce(scrollRef, contentRef);
  const scrollbar = useScrollbarWidth(scrollRef, contentRef);
  return (
    <div className="app-viewport flex overflow-hidden bg-paper">
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        {/* 본문 스크롤 영역 — relative라서 안쪽 absolute 요소(sr-only 등)도 이 영역 기준으로 잘려요. */}
        <div ref={scrollRef} data-app-scroll className="relative flex min-h-0 flex-1 flex-col overflow-y-auto overscroll-y-contain">
          {showTopBar && <NavBar tab={tab} onNavigate={onTab} />}
          <PageContent contentRef={contentRef} width={width} header={header} actions={actions}>{children}</PageContent>
        </div>
        {(actions || showTabs) && (
          <div className="z-10 shrink-0 lg:hidden">
            <BottomBar tab={tab} onTab={onTab} actions={actions} actionsBar={actionsBar} showTabs={showTabs} scrollbar={scrollbar} />
          </div>
        )}
      </div>
    </div>
  );
}

/** 본문 — 가로 20, 위 8, 아래 32, 간격 24(기본). 데스크톱은 틀이 좌우 여백을 줘요. */
export function Body({ className = '', children }) {
  return <div className={`flex flex-1 flex-col gap-6 px-5 pb-8 pt-2 lg:px-0 lg:pb-12 lg:pt-4 ${className}`}>{children}</div>;
}
