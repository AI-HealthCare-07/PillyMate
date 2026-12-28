import { Bell, Check } from 'lucide-react';
import { Button } from '../ui/Button.jsx';
import { Logo } from '../ui/misc.jsx';
import { AppShell } from '../ui/layout.jsx';

const BENEFITS = [
  '찍기만 하면 약 이름, 용량을 읽어요',
  '우리 아이 나이에 맞춘 복약 가이드',
  '먹일 시간 알림, 먹였는지 기록까지',
  '가족, 선생님과 함께 돌보고 투약의뢰서까지',
];
const SAMPLE_MEDS = [['어린이 해열 시럽', '5mL, 3회'], ['항생제 건조시럽', '4mL, 2회']];
const SAMPLE_PEOPLE = [['엄', 'bg-mark-soft'], ['아', 'bg-brand-soft'], ['쌤', 'bg-med-terra-soft']];
const CORNERS = ['-left-0.5 -top-0.5 border-l-[3px] border-t-[3px]', '-right-0.5 -top-0.5 border-r-[3px] border-t-[3px]', '-bottom-0.5 -left-0.5 border-b-[3px] border-l-[3px]', '-bottom-0.5 -right-0.5 border-b-[3px] border-r-[3px]'];
const MARKED = 'bg-[linear-gradient(transparent_45%,theme(colors.mark.DEFAULT)_45%)] px-0.5';

/** 첫 화면의 예시 그림 — 처방전과 복약 알림. 장식이라 화면 읽기에서 빼고, 안의 버튼 모양도 누를 수 없어요. */
function SampleCards() {
  return (
    <div aria-hidden className="relative mx-auto h-[344px] w-full max-w-[390px] select-none break-keep">
      <div className="absolute left-6 top-2 w-[258px] max-w-[calc(100%-48px)] -rotate-[5deg] motion-safe:animate-float">
        <div className="rounded-sm border border-line bg-surface px-4 pb-5 pt-3.5 shadow-raised">
          <div className="flex items-baseline justify-between border-b-2 border-ink pb-1.5">
            <span className="text-16 font-bold tracking-[0.2em]">처방전</span>
            <span className="text-12 text-muted">행복소아과의원</span>
          </div>
          <div className="mb-1.5 mt-3 h-1.5 w-3/5 rounded-pill bg-sunk" />
          <div className="mb-3.5 h-1.5 w-[42%] rounded-pill bg-sunk" />
          <div className="relative px-2 py-1">
            {CORNERS.map((c) => <span key={c} className={`absolute size-4 border-brand ${c}`} />)}
            {SAMPLE_MEDS.map(([name, dose]) => (
              <div key={name} className="flex justify-between gap-2 py-[5px] text-13 font-semibold">
                <span className={MARKED}>{name}</span>
                <span className={`whitespace-nowrap ${MARKED}`}>{dose}</span>
              </div>
            ))}
          </div>
          <div className="mt-4 h-1.5 w-3/4 rounded-pill bg-sunk" />
        </div>
      </div>
      <div className="absolute right-[18px] top-[172px] w-[262px] max-w-[calc(100%-36px)] rotate-3 motion-safe:animate-float motion-safe:[animation-delay:-2s]">
        <div className="rounded-2xl bg-brand p-4 text-on-brand shadow-raised">
          <div className="flex items-center gap-1.5 text-13 font-semibold"><Bell size={15} className="text-mark" />먹일 시간이에요</div>
          <div className="mt-2 flex items-baseline justify-between gap-2">
            <span className="text-28 font-bold">저녁 6:00</span>
            <span className="text-13">해열 시럽 5mL</span>
          </div>
          <div className="mt-3 flex items-center gap-2.5 text-ink">
            <span className="flex h-10 flex-1 items-center justify-center gap-1.5 rounded-lg bg-mark text-14 font-bold"><Check size={16} strokeWidth={3} />먹였어요</span>
            <span className="flex pl-1.5">
              {SAMPLE_PEOPLE.map(([who, tone]) => (
                <span key={who} className={`-ml-1.5 flex size-7 items-center justify-center rounded-pill border-2 border-surface text-12 font-bold ${tone}`}>{who}</span>
              ))}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}

/** 처음 들어온 사람이 보는 첫 화면 — 서비스 소개와 로그인, 가입 버튼. 휴대폰에서는 버튼이 늘 화면 아래에 있어요. */
export function LoginIntro({ onLogin, onSignup }) {
  const buttons = (
    <>
      <Button className="w-full lg:w-auto lg:flex-1" onClick={onLogin}>로그인</Button>
      <Button variant="secondary" className="w-full lg:w-auto lg:flex-1 lg:!px-3" onClick={onSignup}>처음이에요, 가입할게요</Button>
    </>
  );
  return (
    <AppShell showTabs={false} showTopBar={false} width="wide" actions={{ mobile: buttons, desktop: null }} actionsBar={false}>
      <div className="flex flex-1 flex-col gap-7 pb-6 pt-5 lg:grid lg:grid-cols-[minmax(0,1fr)_390px] lg:items-center lg:gap-16 lg:py-12 xl:grid-cols-[minmax(0,1fr)_546px]">
        <div className="contents lg:flex lg:flex-col lg:gap-8">
          <div className="flex flex-col gap-4 px-5 lg:gap-8 lg:px-0">
            <Logo size={44} />
            <h1 className="break-keep text-28 font-bold lg:text-32">처방전 한 장이면<br />아이 약 챙기기 끝</h1>
          </div>
          <ul className="order-last flex flex-col gap-2 px-5 lg:order-none lg:gap-3 lg:px-0">
            {BENEFITS.map((text) => (
              <li key={text} className="flex items-center gap-2.5 text-15 font-medium lg:text-16">
                <span className="size-[5px] shrink-0 rounded-pill bg-brand" aria-hidden />
                {text}
              </li>
            ))}
          </ul>
          <div className="hidden max-w-[460px] gap-3 lg:flex">{buttons}</div>
        </div>
        <div className="xl:h-[482px]"><div className="xl:w-[390px] xl:origin-top-left xl:scale-[1.4]"><SampleCards /></div></div>
      </div>
    </AppShell>
  );
}
