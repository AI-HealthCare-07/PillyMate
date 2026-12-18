import { useState } from 'react';
import { createPortal } from 'react-dom';
import { ScanLine, X } from 'lucide-react';
import { guardianIdOf } from '../../api/authSession.js';
import { dateParts } from '../../state/records.jsx';
import { IconButton } from '../ui/Button.jsx';

const dismissed = new Set();
const DOC_NAME = { PRESCRIPTION: '처방전', PILL_BAG: '약봉투' };

export function UncheckedPrescriptionPopup({ childId, pending, go }) {
  const [closed, setClosed] = useState(null);
  const ids = pending.map((v) => v.prescriptionId).sort();
  const key = JSON.stringify([guardianIdOf(), childId, ids]);
  if (closed === key || dismissed.has(key)) return null;

  // 건강기록의 최근 날짜순을 따르고, 같은 날이면 나중에 올린 처방을 보여요.
  const latest = pending.reduce((a, b) => (
    a.date === b.date && (b.uploadedAt ?? '') > (a.uploadedAt ?? '') ? b : a
  ));
  const { month, day } = dateParts(latest.date);
  const source = DOC_NAME[latest.sourceType];
  const multiple = pending.length > 1;
  const close = () => {
    dismissed.add(key);
    setClosed(key);
  };

  return createPortal(
    <aside key={key} className="fixed inset-x-4 top-14 z-20 rounded-2xl border border-line bg-surface px-3 py-2.5 shadow-raised motion-safe:animate-notice-in lg:left-auto lg:right-6 lg:top-16 lg:w-full lg:max-w-[380px]">
      <div className="flex items-center gap-2">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-mark text-mark-ink" aria-hidden>
          <ScanLine size={18} strokeWidth={1.9} />
        </span>
        <div role="status" className="min-w-0 flex-1 break-words">
          <h2 className="text-14 font-bold leading-tight">확인하지 않은 처방이 {multiple && `${pending.length}개 `}있어요</h2>
          <p className="mt-0.5 line-clamp-2 text-12 leading-tight text-muted">
            {month}월 {day}일 {latest.title}{source && ` (${source})`} · 약 {latest.meds.length}개
          </p>
        </div>
        <div className="flex shrink-0 items-center">
          <button
            type="button"
            onClick={() => go('confirm', { prescriptionId: latest.prescriptionId })}
            className="inline-flex min-h-11 shrink-0 items-center whitespace-nowrap rounded-md bg-brand px-2.5 text-13 font-semibold text-on-brand hover:bg-brand-hover"
          >
            확인하기
          </button>
          <IconButton icon={X} label="닫기" onClick={close} className="-mr-2" />
        </div>
      </div>
    </aside>,
    document.body,
  );
}
