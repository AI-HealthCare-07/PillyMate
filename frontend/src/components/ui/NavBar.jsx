import { useEffect, useState } from 'react';
import { Check, ChevronDown, FileText, House, LogOut, MessageCircle, ScanLine, Settings2, UserRound, UserX } from 'lucide-react';
import { Avatar, Logo } from './misc.jsx';
import { Popover } from './Popover.jsx';
import { NotificationMenu } from './Notifications.jsx';
import { useSelectedChild } from '../../state/selectedChild.jsx';
import { ChildSwitchSheet } from '../child/ChildSwitchSheet.jsx';
import { GenderMark } from '../child/gender.jsx';
import { signOut } from '../../api/authSession.js';

/** 주요 메뉴 — 모바일은 하단 탭 바, 데스크톱(lg)은 왼쪽에 놓여요. */
export const TABS = [
  { key: 'home', label: '홈', icon: House },
  { key: 'history', label: '기록', icon: FileText },
  { key: 'upload', label: '처방 올리기', icon: ScanLine },
  { key: 'chat', label: 'Pilly Chat', icon: MessageCircle },
  { key: 'my', label: 'MY', icon: UserRound },
];

/**
 * 상단 바 — (모바일) 왼쪽 로고, 오른쪽 알림 버튼과 아이 전환 칩. 데스크톱 주요 메뉴는 왼쪽 사이드 메뉴(layout.jsx)에 있어요.
 * 데스크톱에서는 아이 전환 칩을 눌러 아이 정보 관리(MY)·로그아웃 메뉴도 열 수 있어요.
 * 높이: 모바일 56, 데스크톱(lg) 64.
 */
export function NavBar({ onNavigate }) {
  return (
    <header data-app-header className="sticky top-0 z-30 border-b border-line bg-paper/95 backdrop-blur lg:border-b-0">
      <div className="relative flex h-14 items-center gap-3 pl-5 pr-3 lg:h-16 lg:px-10 xl:px-14">
        <button type="button" onClick={() => onNavigate?.('home')} aria-label="PillyMate 홈으로" className="flex min-h-11 shrink-0 items-center rounded-md lg:hidden">
          <Logo size={24} />
        </button>
        <div className="ml-auto flex min-w-0 items-center gap-1.5">
          <NotificationMenu onNavigate={onNavigate} />
          <ChildMenu onNavigate={onNavigate} />
        </div>
      </div>
    </header>
  );
}

/** 아이 전환 칩 + 펼침 메뉴. 아이를 바로 바꾸고, 아이 관리·추가·로그아웃으로 갈 수 있어요. */
export function ChildMenu({ onNavigate }) {
  const { childList, childId, child, selectChild, status } = useSelectedChild();
  // 목록을 받는 중이거나 실패했을 때 '아이 없음'으로 보이면 아이가 사라진 것처럼 보여요.
  const name = child?.name ?? (status === 'error' ? '불러오기 실패' : status === 'ready' ? '아이 없음' : '불러오는 중');

  const [desktop] = useState(() => window.matchMedia('(min-width: 1024px)'));
  const [wide, setWide] = useState(desktop.matches);
  const [sheetOpen, setSheetOpen] = useState(false);
  useEffect(() => {
    const resize = () => {
      setWide(desktop.matches);
      setSheetOpen(false);
    };
    desktop.addEventListener('change', resize);
    return () => desktop.removeEventListener('change', resize);
  }, [desktop]);

  const trigger = ({ open, toggle, props }) => (
    <button
      type="button"
      onClick={toggle}
      aria-label={`아이 바꾸기, 지금은 ${name}`}
      className={`inline-flex h-11 min-w-0 max-w-full items-center gap-1.5 rounded-pill border py-1.5 pl-1.5 pr-3 transition-colors ${open ? 'border-brand bg-brand-soft' : 'border-line bg-surface hover:bg-paper'}`}
      {...props}
    >
      {child ? <Avatar name={name} gender={child.gender} size={28} /> : <span className="size-7 rounded-full bg-sunk" aria-hidden />}
      <span className="min-w-0 max-w-[22vw] truncate text-15 font-semibold sm:max-w-[10rem]" title={name}>{name}</span>
      <GenderMark gender={child?.gender} size={13} />
      <ChevronDown size={16} className={`text-muted transition-transform ${open ? 'rotate-180' : ''}`} aria-hidden />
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
                      <span className="flex flex-1 flex-col">
                        <span className="flex items-center gap-1">
                          <span className={`text-15 font-semibold ${on ? 'text-brand' : ''}`}>{c.name}</span>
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
