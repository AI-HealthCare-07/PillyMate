import { useId } from 'react';
import { Check } from 'lucide-react';

/**
 * 자녀 성별 — 서버 값(GET·POST·PATCH /children의 gender)은 'MALE' | 'FEMALE' | null(미선택)이에요.
 * 성별에 따른 프로필 색·기호는 여기 한 곳에서만 정해요. 성별이 없으면(null) 기존 중립 프로필을 그대로 써요.
 * 색만으로 구분하지 않도록 항상 ♂·♀ 기호(SVG)를 함께 보여 주고, 기호에는 '남아'·'여아' 이름을 붙여요.
 */
export const GENDERS = {
  MALE: { label: '남아', soft: 'bg-boy-soft', ink: 'text-boy-ink', ring: 'ring-boy-ink/20', Icon: MaleIcon },
  FEMALE: { label: '여아', soft: 'bg-girl-soft', ink: 'text-girl-ink', ring: 'ring-girl-ink/20', Icon: FemaleIcon },
};

/** 성별 정보 — 모르는 값이나 null이면 null(중립) */
export const genderOf = (gender) => GENDERS[gender] ?? null;

/**
 * 아바타 색 — 성별이 없으면 기존 중립 색(크림 바탕 + 테라코타 글자).
 * 성별 바탕은 선택된 줄의 라이트 세이지와 비슷해서, 옅은 안쪽 테두리로 원 모양을 살려요.
 */
export const avatarTone = (gender) => {
  const g = genderOf(gender);
  return g ? `${g.soft} ${g.ink} ring-1 ring-inset ${g.ring}` : 'bg-mark-soft text-terra-ink';
};

/** ♂ — 원 + 오른쪽 위 화살표 */
export function MaleIcon({ size = 16, className = '', ...props }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.25} strokeLinecap="round" strokeLinejoin="round" className={className} {...props}>
      <circle cx="10" cy="14" r="6" />
      <path d="M14.5 9.5 20 4M15 4h5v5" />
    </svg>
  );
}

/** ♀ — 원 + 아래 십자 */
export function FemaleIcon({ size = 16, className = '', ...props }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.25} strokeLinecap="round" strokeLinejoin="round" className={className} {...props}>
      <circle cx="12" cy="9" r="6" />
      <path d="M12 15v7M8.5 18.5h7" />
    </svg>
  );
}

/** 이름 옆 작은 성별 기호. 화면 읽기 프로그램에는 '남아'·'여아'로 읽혀요. 성별이 없으면 아무것도 그리지 않아요. */
export function GenderMark({ gender, size = 14, className = '' }) {
  const g = genderOf(gender);
  if (!g) return null;
  return <g.Icon size={size} role="img" aria-label={g.label} className={`shrink-0 ${g.ink} ${className}`} />;
}

/** 아이 관리 화면의 성별 배지 — 기호 + 남아/여아 */
export function GenderBadge({ gender, className = '' }) {
  const g = genderOf(gender);
  if (!g) return null;
  return (
    <span className={`inline-flex items-center gap-1 rounded-pill px-2 py-0.5 text-12 font-semibold text-ink ${g.soft} ${className}`}>
      <g.Icon size={13} className={g.ink} aria-hidden />
      {g.label}
    </span>
  );
}

/**
 * 아이 추가·편집 폼의 성별 선택 — 남아·여아 두 칸 중 하나만 골라요(라디오 그룹).
 * 선택 항목이라 처음엔 아무것도 고르지 않은 상태이고, 고른 칸을 다시 누르면 선택을 해제해요(null).
 * 칸 모양(높이 52, 모서리 10, 가로 여백 16, 바탕·테두리)은 입력칸(Field)과 같아요.
 */
export function GenderSelect({ value, onChange, className = '' }) {
  const labelId = useId();
  const pick = (key) => onChange(value === key ? null : key);
  const move = (e) => {
    // 라디오 그룹 키보드: 방향키로 옆 칸을 골라요.
    if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(e.key)) return;
    e.preventDefault();
    const next = value === 'MALE' ? 'FEMALE' : 'MALE';
    onChange(next);
    e.currentTarget.parentElement?.querySelector(`[data-gender="${next}"]`)?.focus();
  };
  return (
    <div className={`flex flex-col gap-2 ${className}`}>
      <span id={labelId} className="text-14 font-semibold text-ink">
        성별 <span className="font-medium text-muted">(선택)</span>
      </span>
      <div role="radiogroup" aria-labelledby={labelId} className="grid grid-cols-2 gap-3">
        {Object.entries(GENDERS).map(([key, g], i) => {
          const on = value === key;
          return (
            <button
              key={key}
              type="button"
              role="radio"
              aria-checked={on}
              aria-label={g.label}
              data-gender={key}
              // 아무것도 고르지 않았으면 첫 칸, 골랐으면 고른 칸으로 Tab이 들어와요.
              tabIndex={on || (!value && i === 0) ? 0 : -1}
              onClick={() => pick(key)}
              onKeyDown={move}
              className={`flex h-13 items-center gap-2.5 rounded-md border px-4 text-left text-16 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-soft ${on ? 'border-brand bg-brand-soft font-semibold text-brand' : 'border-edge/50 bg-surface font-medium text-ink hover:border-edge/70 hover:bg-paper'}`}
            >
              <span className={`flex size-8 shrink-0 items-center justify-center rounded-full ${g.soft} ${g.ink}`} aria-hidden>
                <g.Icon size={17} />
              </span>
              <span className="flex-1">{g.label}</span>
              <span
                className={`flex size-5 shrink-0 items-center justify-center rounded-full border-[1.5px] transition-colors duration-150 ${on ? 'border-brand bg-brand text-on-brand' : 'border-edge bg-surface'}`}
                aria-hidden
              >
                {on && <Check size={13} strokeWidth={3} />}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
