import { efficacyOf } from '../../data/efficacy.js';

/**
 * 약 이름 옆 약효 분류 배지 (해열진통제, 항생제 등). 홈 오늘 약 카드와 기록 달력 팝오버가 같이 써요.
 * 분류는 식약처 허가 정보로 검수한 약 데이터(drug_refs.json)에서 제품 이름 → 성분 순으로 찾아요.
 * 찾지 못한 약은 짐작하지 않고 배지를 그리지 않아요.
 * 마우스를 올리면(title) 효능 한 줄 설명이 보여요.
 * inline-flex라서 먹인 약의 취소선이 배지까지 내려오지 않아요.
 */
export function EfficacyBadge({ med }) {
  const info = efficacyOf(med);
  if (!info) return null;
  return (
    <span
      title={info.summary ?? undefined}
      className="inline-flex max-w-full items-center rounded-pill border border-transparent bg-lav px-2 py-px text-12 font-semibold text-lav-ink"
    >
      <span className="sr-only">약효 분류: </span>
      <span className="break-keep">{info.label}</span>
    </span>
  );
}
