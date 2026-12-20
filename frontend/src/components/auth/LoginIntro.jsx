import { Bell, BookOpen, Camera, Users } from 'lucide-react';
import { MascotIllustration } from '../ui/illustrations.jsx';

const BENEFITS = [
  [Camera, '찍기만 하면 약 이름·용량을 읽어요'],
  [BookOpen, '우리 아이 나이에 맞춘 복약 가이드'],
  [Bell, '먹일 시간 알림, 먹였는지 기록까지'],
  [Users, '가족·선생님과 함께 돌보고 투약의뢰서까지'],
];

/** 로그인 화면의 서비스 소개 — 휴대폰에서는 로그인 칸이 바로 보이게 작게, 컴퓨터에서는 크게 보여요. */
export function LoginIntro() {
  return (
    <div className="flex flex-col gap-4 lg:gap-8">
      <div className="flex items-center justify-between gap-2">
        <h1 className="break-keep text-28 font-bold lg:text-32 lg:text-brand">
          처방전 한 장이면<br />아이 약 챙기기 끝
        </h1>
        <MascotIllustration className="size-[72px] shrink-0 lg:size-[88px]" />
      </div>
      <ul className="flex flex-col gap-2 lg:gap-3.5">
        {BENEFITS.map(([Icon, text]) => (
          <li key={text} className="flex items-center gap-3 text-15 font-medium lg:text-16">
            <span className="inline-flex size-9 shrink-0 items-center justify-center rounded-md bg-sunk text-brand lg:size-10 lg:bg-surface">
              <Icon size={20} aria-hidden />
            </span>
            {text}
          </li>
        ))}
      </ul>
    </div>
  );
}
