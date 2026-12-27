import { AlertTriangle } from 'lucide-react';

const tones = {
  danger: { box: 'bg-danger-soft', mark: 'text-danger' },
  caution: { box: 'bg-med-terra-soft', mark: 'text-med-terra-ink' },
};

/** 확인 창 안의 주의 안내 — 색은 바탕, 아이콘, 제목에만 쓰고 본문은 읽기 쉬운 기본 글자색이에요. */
export function DialogNotice({ tone = 'caution', title, role, children }) {
  const { box, mark } = tones[tone];
  return (
    <div role={role} className={`flex shrink-0 flex-col gap-1.5 break-words break-keep rounded-xl p-4 text-14 text-ink ${box}`}>
      <p className={`flex items-center gap-2 text-15 font-bold ${mark}`}>
        <AlertTriangle size={17} strokeWidth={2.25} className="shrink-0" aria-hidden />
        {title}
      </p>
      {children}
    </div>
  );
}
