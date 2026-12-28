import { useEffect, useState } from 'react';
import { Check, ChevronDown, FileText, House, LogOut, MessageCircle, ScanLine, Settings2, UserRound, UserX } from 'lucide-react';
import { Avatar, Logo } from './misc.jsx';
import { Popover } from './Popover.jsx';
import { NotificationMenu } from './Notifications.jsx';
import { useSelectedChild } from '../../state/selectedChild.jsx';
import { ChildSwitchSheet } from '../child/ChildSwitchSheet.jsx';
import { GenderMark } from '../child/gender.jsx';
import { signOut } from '../../api/authSession.js';

/** 주요 메뉴는 모바일에서 아래에, 데스크톱에서는 위에 놓여요. */
export const TABS = [
  { key: 'home', label: '홈', icon: House },
  { key: 'history', label: '기록', icon: FileText },
  { key: 'upload', label: '처방 올리기', icon: ScanLine },
  { key: 'chat', label: 'Pilly Chat', icon: MessageCircle },
  { key: 'my', label: 'MY', icon: UserRound },
];

/** 상단 바 바탕에 따른 색. brand는 아래 올리브 머리와 이어지게 바탕을 꽉 채우고, 구분선은 데스크톱에서만 보여요. */
const NAV_TONES = {
  paper: {
    bar: 'border-line bg-paper/95 backdrop-blur lg:bg-paper/85',
    divider: 'bg-line',
    tab: 'text-muted hover:text-ink aria-[current=page]:text-ink aria-[current=page]:after:bg-brand',
  },
  brand: {
    bar: 'border-brand bg-brand lg:border-on-brand/20',
    divider: 'bg-on-brand/25',
    tab: 'text-brand-soft hover:text-on-brand aria-[current=page]:text-on-brand aria-[current=page]:after:bg-mark',
  },
};

/** 데스크톱에서는 로고 옆에 주요 메뉴를, 맨 오른쪽에 MY를 둬요. tone="brand"는 올리브 머리가 있는 화면에서 써요. */
export function NavBar({ tab, onNavigate, tone = 'paper' }) {
  const brand = tone === 'brand';
  const colors = NAV_TONES[tone];
  const [desktop] = useState(() => window.matchMedia('(min-width: 1024px)'));
  const [wide, setWide] = useState(desktop.matches);
  useEffect(() => {
    const resize = () => setWide(desktop.matches);
    desktop.addEventListener('change', resize);
    return () => desktop.removeEventListener('change', resize);
  }, [desktop]);

  // 화면 너비가 바뀌어도 열린 알림을 유지하고 Tab 순서를 화면과 맞춰요.
  const notifications = <NotificationMenu key="notifications" tone={tone} onNavigate={onNavigate} />;
  const child = <ChildMenu key="child" wide={wide} pill={brand} onNavigate={onNavigate} />;
  const divider = <span key="divider" className={`h-4 w-px ${colors.divider}`} aria-hidden />;
  const tabClass = `relative h-full items-center justify-center whitespace-nowrap text-15 font-medium aria-[current=page]:font-bold after:absolute after:inset-x-0 after:-bottom-px after:h-0.5 ${colors.tab}`;

  return (
    <header data-app-header data-tone={tone} className={`sticky top-0 z-30 border-b lg:h-14 lg:shrink-0 ${colors.bar} ${brand ? 'h-14 shrink-0' : ''}`}>
      <div className={`relative pl-5 pr-3 lg:static lg:h-full lg:px-10 xl:px-14 ${brand ? 'h-full' : 'h-14'}`}>
        <div className="mx-auto flex h-full w-full items-center gap-3 lg:relative lg:max-w-content lg:gap-8">
          <button type="button" onClick={() => onNavigate?.('home')} aria-label="PillyMate 홈으로" className="flex min-h-11 shrink-0 items-center rounded-md">
            <Logo size={24} onDark={brand} />
          </button>
          <nav aria-label="주요 메뉴" className="hidden h-full shrink-0 gap-4 lg:flex">
            {TABS.filter(({ key }) => key !== 'my').map(({ key, label }) => (
              <button
                key={key}
                type="button"
                aria-current={tab === key ? 'page' : undefined}
                onClick={() => onNavigate?.(key)}
                // 짧은 탭도 누르는 폭은 44px 이상이게, 보이는 간격은 그대로 두고 영역만 넓혀요.
                className={`flex px-1.5 before:absolute before:inset-y-0 before:left-1/2 before:w-full before:min-w-11 before:-translate-x-1/2 ${tabClass}`}
              >
                {label}
              </button>
            ))}
          </nav>
          <div className="ml-auto flex min-w-0 items-center gap-1.5 lg:h-full lg:gap-4">
            {wide ? [child, divider, notifications] : [notifications, child]}
            <button
              type="button"
              aria-current={tab === 'my' ? 'page' : undefined}
              onClick={() => onNavigate?.('my')}
              className={`hidden min-w-11 gap-1.5 lg:flex ${tabClass}`}
            >
              <UserRound size={20} strokeWidth={1.75} aria-hidden />
              MY
            </button>
          </div>
        </div>
      </div>
    </header>
  );
}

/** 아이 전환 칩 + 펼침 메뉴. 아이를 바로 바꾸고, 아이 관리·추가·로그아웃으로 갈 수 있어요. pill: 데스크톱에서도 얼굴이 있는 알약 모양 */
export function ChildMenu({ onNavigate, wide, pill = false }) {
  const { childList, childId, child, selectChild, status } = useSelectedChild();
  // 목록을 받는 중이거나 실패했을 때 '아이 없음'으로 보이면 아이가 사라진 것처럼 보여요.
  const name = child?.name ?? (status === 'error' ? '불러오기 실패' : status === 'ready' ? '아이 없음' : '불러오는 중');

  const [sheetOpen, setSheetOpen] = useState(false);
  useEffect(() => {
    if (wide) setSheetOpen(false);
  }, [wide]);

  const trigger = ({ open, toggle, props }) => (
    <button
      type="button"
      onClick={toggle}
      aria-label={`아이 바꾸기, 지금은 ${name}`}
      className={`inline-flex h-11 min-w-0 max-w-full items-center gap-1.5 rounded-pill border py-1.5 pl-1.5 pr-3 text-ink transition-colors ${pill ? '' : 'lg:rounded-md lg:pl-3'} ${open ? 'border-brand bg-brand-soft' : 'border-line bg-surface hover:bg-paper'}`}
      {...props}
    >
      {(pill || !wide) && (child ? <Avatar name={name} gender={child.gender} size={28} /> : <span className="size-7 rounded-full bg-sunk" aria-hidden />)}
      <span className="min-w-0 max-w-[22vw] truncate text-15 font-semibold sm:max-w-[10rem]" title={name}>{name}</span>
      <GenderMark gender={child?.gender} size={13} />
      <ChevronDown size={16} className={`text-muted transition-transform lg:shrink-0 ${open ? 'rotate-180' : ''}`} aria-hidden />
    </button>
  );

  if (!wide) {
    return (
      <>
        {trigger({
          open: sheetOpen,
          toggle: () => setSheetOpen(true),
          props: { 'aria-haspopup': 'dialog', 'aria-expanded': sheetOpen },
        })}
        <ChildSwitchSheet open={sheetOpen} onClose={() => setSheetOpen(false)} go={onNavigate} />
      </>
    );
  }

  return (
    <Popover label="아이 선택과 메뉴" className="w-[280px] p-2" trigger={trigger}>
      {({ close }) => {
        const go = (key) => {
          close();
          onNavigate?.(key);
        };
        return (
          <>
            <p className="px-3 pb-1 pt-2 text-13 font-medium text-faint">지금 볼 아이</p>
            {!childList.length && <p className="px-3 py-2 text-14 text-muted">등록된 아이가 없어요.</p>}
            <ul>
              {childList.map((c) => {
                const on = c.id === childId;
                return (
                  <li key={c.id}>
                    <button
                      type="button"
                      aria-pressed={on}
                      onClick={() => {
                        selectChild(c.id);
                        close();
                      }}
                      className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left ${on ? 'bg-brand-soft' : 'hover:bg-paper'}`}
                    >
                      <Avatar name={c.name} gender={c.gender} size={34} />
                      <span className="flex min-w-0 flex-1 flex-col">
                        <span className="flex items-center gap-1">
                          <span className={`truncate text-15 font-semibold ${on ? 'text-brand' : ''}`} title={c.name}>{c.name}</span>
                          <GenderMark gender={c.gender} size={13} />
                        </span>
                        <span className="text-13 text-muted">{c.age}, {c.weight}</span>
                      </span>
                      {on && <Check size={18} strokeWidth={2.5} className="text-brand" aria-hidden />}
                    </button>
                  </li>
                );
              })}
            </ul>
            <div className="my-2 border-t border-line" />
            <MenuItem icon={Settings2} onClick={() => go('my')}>아이 정보 관리</MenuItem>
            {/* 로그아웃: 토큰을 지우고 앱을 새로 불러와 아이·기록·처방 올리기 임시 데이터를 모두 비워요. */}
            <MenuItem icon={LogOut} onClick={() => { close(); signOut(); }} muted>로그아웃</MenuItem>
            <MenuItem icon={UserX} onClick={() => go('withdraw')} muted>회원 탈퇴</MenuItem>
          </>
        );
      }}
    </Popover>
  );
}

function MenuItem({ icon: Icon, muted, children, ...props }) {
  return (
    <button
      type="button"
      className={`flex min-h-11 w-full items-center gap-3 rounded-lg px-3 py-2.5 text-15 font-medium hover:bg-paper ${muted ? 'text-muted' : 'text-ink'}`}
      {...props}
    >
      <Icon size={19} strokeWidth={1.75} aria-hidden />
      {children}
    </button>
  );
}
