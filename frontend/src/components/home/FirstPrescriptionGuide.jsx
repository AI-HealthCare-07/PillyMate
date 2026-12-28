import { ScanLine } from 'lucide-react';
import { Button } from '../ui/Button.jsx';
import { RxPaperIllustration } from '../ui/illustrations.jsx';

const STEPS = [
  ['처방전이나 약봉투를 찍어요', '이름과 주민번호는 가리고 찍어요'],
  ['표시된 칸만 확인해요', '잘못 읽은 곳이 있으면 고쳐 주세요'],
  ['가이드와 알림이 준비돼요', '먹일 시간에 알려 드려요'],
];

export function FirstPrescriptionGuide({ name, onUpload }) {
  return (
    <section className="flex flex-col gap-5 rounded-2xl border border-line bg-surface p-5 shadow-lift xl:p-6">
      <div className="flex items-center gap-3">
        <RxPaperIllustration className="size-16 shrink-0 xl:size-20" />
        <h2 className="break-keep text-20 font-bold xl:text-22">{name}의 첫 처방을 등록해 볼까요?</h2>
      </div>
      <ol className="flex flex-col gap-4">
        {STEPS.map(([title, description], index) => (
          <li key={title} className="flex items-start gap-3">
            <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-brand-soft text-14 font-bold text-brand" aria-hidden>
              {index + 1}
            </span>
            <div>
              <p className="text-16 font-semibold">{title}</p>
              <p className="mt-0.5 text-14 text-muted">{description}</p>
            </div>
          </li>
        ))}
      </ol>
      <Button className="gap-2" onClick={onUpload}>
        <ScanLine size={20} aria-hidden />처방 올리기
      </Button>
    </section>
  );
}
