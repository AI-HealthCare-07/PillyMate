import { Bell, BookOpen, Camera, Mail, MessageCircle } from 'lucide-react';
import { Button } from '../ui/Button.jsx';
import { MascotIllustration } from '../ui/illustrations.jsx';
import { AppShell } from '../ui/layout.jsx';
import { Logo } from '../ui/misc.jsx';

const BENEFITS = [
  [Camera, '찍기만 하면 약 이름·용량을 읽어요'],
  [BookOpen, '우리 아이 나이에 맞춘 복약 가이드'],
  [Bell, '먹일 시간 알림, 먹였는지 기록까지'],
];

export function Welcome({ onEmail, onKakao, onLogin }) {
  return (
    <AppShell showTabs={false} showTopBar={false}>
      <div className="mx-auto flex w-full max-w-md flex-1 flex-col gap-8 px-5 pb-[max(16px,env(safe-area-inset-bottom))] pt-6 lg:justify-center lg:py-12">
        <Logo size={26} />
        <div className="flex flex-1 flex-col justify-center gap-6 lg:flex-none">
          <div className="flex items-center justify-between gap-2">
            <h1 className="break-keep text-28 font-bold min-[390px]:text-32">
              처방전 한 장이면<br />아이 약 챙기기 끝
            </h1>
            <MascotIllustration className="size-20 shrink-0 min-[390px]:size-[88px]" />
          </div>
          <ul className="flex flex-col gap-3.5">
            {BENEFITS.map(([Icon, text]) => (
              <li key={text} className="flex items-center gap-3 text-16 font-medium">
                <span className="inline-flex size-10 shrink-0 items-center justify-center rounded-md bg-sunk text-brand">
                  <Icon size={20} aria-hidden />
                </span>
                {text}
              </li>
            ))}
          </ul>
        </div>
        <div className="flex flex-col gap-2.5">
          <Button className="gap-2" onClick={onEmail}>
            <Mail size={20} aria-hidden />이메일로 시작하기
          </Button>
          <button
            type="button"
            className="inline-flex h-13 items-center justify-center gap-2 rounded-lg bg-[#FEE500] text-16 font-semibold text-ink"
            onClick={onKakao}
          >
            <MessageCircle size={20} className="fill-current" aria-hidden />카카오로 시작하기
          </button>
          <button type="button" className="min-h-11 text-15 font-semibold text-muted hover:underline" onClick={onLogin}>
            이미 계정이 있어요
          </button>
        </div>
      </div>
    </AppShell>
  );
}
