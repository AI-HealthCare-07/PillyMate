import { useEffect, useState } from 'react';
import { Check, Plus, ChevronDown } from 'lucide-react';
import logoUrl from '../../assets/pillymate-logo.svg';
import logoOnDarkUrl from '../../assets/pillymate-logo-on-dark.svg';
import { avatarTone } from '../child/gender.jsx';

/** 아이 프로필 원 — 이름 첫 글자. gender('MALE'|'FEMALE')가 있으면 성별 색, 없으면 기존 중립 색이에요. */
export function Avatar({ name, gender = null, size = 28 }) {
  return (
    <span
      className={`inline-flex shrink-0 items-center justify-center rounded-full font-bold ${avatarTone(gender)}`}
      style={{ width: size, height: size, fontSize: Math.round(size * 0.42) }}
      aria-hidden
    >
      {name[0]}
    </span>
  );
}

/** 1초 안에 끝나는 불러오기에는 안내를 띄우지 않아요. 더 걸릴 때만 children을 보여요. */
export function SlowOnly({ delay = 1000, children }) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), delay);
    return () => clearTimeout(timer);
  }, [delay]);
  return slow ? children : null;
}

/** 헤더 오른쪽 아이 전환 버튼 — 높이 44, 모서리 22 */
export function ChildSwitcher({ name, gender = null, onClick }) {
  return (
    <button type="button" onClick={onClick} className="inline-flex h-11 items-center gap-1.5 rounded-pill border border-line bg-surface py-2 pl-2 pr-3 hover:bg-paper" aria-label={`아이 바꾸기, 지금은 ${name}`}>
      <Avatar name={name} gender={gender} size={26} />
      <span className="text-15 font-semibold">{name}</span>
      <ChevronDown size={16} className="text-muted" aria-hidden />
    </button>
  );
}

/** 알레르기 선택 칩 — 패딩 11/14, 모서리 22 */
export function SelectChip({ selected, add, children, ...props }) {
  return (
    <button
      type="button"
      aria-pressed={add ? undefined : selected}
      className={`inline-flex min-h-11 items-center gap-1.5 rounded-pill border px-3.5 py-2 text-14 ${selected ? 'border-brand bg-brand-soft font-semibold text-brand' : 'border-line bg-surface font-medium text-ink hover:bg-paper'}`}
      {...props}
    >
      {selected && <Check size={16} strokeWidth={2.25} aria-hidden />}
      {add && <Plus size={16} strokeWidth={2} className="text-muted" aria-hidden />}
      {children}
    </button>
  );
}

/** 아이 선택 세그먼트 — 바깥 패딩 4 / 모서리 12, 안쪽 모서리 9 */
export function Segmented({ options, value, onChange, label, onDark = false }) {
  return (
    // onDark: 올리브 머리 위에 놓을 때. 바탕을 직접 칠해서 머리 밖으로 밀려도 글자가 보여요.
    <div role="radiogroup" aria-label={label} className={`relative grid auto-cols-fr grid-flow-col gap-1 overflow-hidden rounded-lg p-1 ${onDark ? 'bg-brand before:absolute before:inset-0 before:bg-on-brand/[0.14]' : 'bg-sunk'}`}>
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={on}
            onClick={() => onChange?.(o.value)}
            className={`relative h-11 min-w-0 truncate whitespace-nowrap rounded-sm px-1 text-15 ${on ? 'bg-surface font-semibold text-ink shadow-card' : onDark ? 'font-medium text-brand-soft hover:text-on-brand' : 'font-medium text-muted hover:text-ink'}`}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

/** 상태 배지 — muted(기본) · faint · warn(확인 필요) · ok(완료) · danger(의료 경고) */
const TAG_TONES = {
  muted: 'bg-sunk text-muted',
  faint: 'bg-paper text-faint',
  warn: 'bg-mark-soft text-mark-ink',
  ok: 'bg-brand-soft text-ok',
  danger: 'bg-danger-soft text-danger',
};

export function Tag({ children, tone = 'muted' }) {
  return (
    <span className={`inline-flex shrink-0 items-center rounded-pill px-2.5 py-1 text-13 font-semibold tracking-normal ${TAG_TONES[tone] ?? TAG_TONES.muted}`}>
      {children}
    </span>
  );
}

const PANEL_TONES = {
  default: 'rounded-xl border border-line bg-surface',
  // 화면의 핵심 카드 — 그림자 없이 모서리만 조금 더 둥글게
  raised: 'rounded-2xl border border-line bg-surface',
};

/** 흰 바탕 + 테두리 + 모서리 14 목록 패널. 행 사이는 위쪽 1px 선. tone="raised"는 화면의 핵심 카드용 */
export function Panel({ className = '', tone = 'default', children, as: As = 'div', ...props }) {
  return (
    <As className={`overflow-hidden ${PANEL_TONES[tone]} ${className}`} {...props}>
      {children}
    </As>
  );
}

export function SectionLabel({ children, className = '' }) {
  return <p className={`text-14 font-medium text-muted ${className}`}>{children}</p>;
}

/** 풀네임 로고. size는 높이(px)이고 y 꼬리까지 포함해요. 너비는 약 4.35배. onDark: 올리브처럼 어두운 바탕용. 원본은 docs/logo */
export function Logo({ size = 28, onDark = false, className = '' }) {
  return (
    <img src={onDark ? logoOnDarkUrl : logoUrl} alt="PillyMate" width={Math.round((size * 1722.1) / 396)} height={size} className={`block shrink-0 ${className}`} />
  );
}

/** 켜고 끄는 스위치 — 52×30, 켜지면 브랜드 색. 라벨은 aria-labelledby나 aria-label로 붙여요. */
export function Switch({ checked, onChange, disabled, className = '', ...props }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={`relative inline-flex h-[30px] w-[52px] shrink-0 items-center rounded-pill transition-colors before:absolute before:-inset-[7px] before:content-[''] disabled:cursor-not-allowed disabled:opacity-40 ${checked ? 'bg-brand' : 'bg-edge/60'} ${className}`}
      {...props}
    >
      <span className={`inline-block size-6 rounded-full bg-surface shadow transition-transform duration-200 ${checked ? 'translate-x-[25px]' : 'translate-x-[3px]'}`} />
    </button>
  );
}
