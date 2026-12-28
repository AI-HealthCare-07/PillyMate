import { TriangleAlert } from 'lucide-react';

/** 아이 줄의 동의 안내 딱지 — 처방을 올릴 수 없거나 곧 막힐 때만 보여요. 자세한 관리는 편집 화면의 '동의 관리'에서 해요. */
export function ConsentNotice({ consent }) {
  if (!consent) return null;
  let text = '';
  if (!consent.health_agreed) text = '건강정보 동의 철회됨 · 처방을 올릴 수 없어요';
  else if (consent.guardian_confirm_required) text = '메일 인증 필요 (처방 등록용)';
  else if (consent.child_consent_required && !consent.child_agreed) {
    text = consent.can_register_prescription && consent.grace_until
      ? `아이 본인 동의 필요 · ${Number(consent.grace_until.slice(5, 7))}월 ${Number(consent.grace_until.slice(8, 10))}일까지`
      : '아이 본인 동의 필요 · 처방을 올릴 수 없어요';
  }
  if (!text) return null;
  return (
    <span className="mt-1 inline-flex items-center gap-1.5 self-start rounded-sm bg-mark-soft px-2.5 py-1 text-13 font-semibold text-mark-ink">
      <TriangleAlert size={14} strokeWidth={2} className="shrink-0" aria-hidden />{text}
    </span>
  );
}
