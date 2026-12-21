// 그림에만 쓰는 색 — 토큰보다 밝은 초록·살구색이라 여기에 모아 둬요.
const PILL = { line: '#293B30', cream: '#FAE6B6', green: '#3B5F47', pink: '#FCE1D4', orange: '#EF9D74', cheek: '#ED9D84' };

/** 큰 알약(보호자)과 기댄 작은 알약(아이) */
export function MascotIllustration({ className }) {
  return (
    <svg viewBox="-56 4 1980 1980" className={className} aria-hidden>
      <g transform="translate(580.5 961.5) rotate(5)">
        <path d="M-502.5 68.5V-420a502.5 502.5 0 0 1 1005 0V68.5Z" fill={PILL.cream} />
        <path d="M-502.5 68.5H502.5V420a502.5 502.5 0 0 1-1005 0Z" fill={PILL.green} />
        <path d="M-502.5 68.5H502.5M-502.5-420a502.5 502.5 0 0 1 1005 0V420a502.5 502.5 0 0 1-1005 0Z" fill="none" stroke={PILL.line} strokeWidth="29" />
        <ellipse cx="-315" cy="-281" rx="79" ry="53" fill={PILL.cheek} />
        <ellipse cx="315" cy="-281" rx="79" ry="53" fill={PILL.cheek} />
        <circle cx="-175" cy="-386.5" r="56" fill={PILL.line} />
        <circle cx="175" cy="-386.5" r="56" fill={PILL.line} />
        <path d="M-70-299Q0-229 70-299" fill="none" stroke={PILL.line} strokeWidth="42" strokeLinecap="round" />
      </g>
      <g transform="translate(1459.5 1465) rotate(-9)">
        <path d="M-343 50V-142a343 343 0 0 1 686 0V50Z" fill={PILL.pink} />
        <path d="M-343 50H343V142a343 343 0 0 1-686 0Z" fill={PILL.orange} />
        <path d="M-343 50H343M-343-142a343 343 0 0 1 686 0V142a343 343 0 0 1-686 0Z" fill="none" stroke={PILL.line} strokeWidth="29" />
        <ellipse cx="-215" cy="-141.5" rx="54" ry="36" fill={PILL.cheek} />
        <ellipse cx="215" cy="-141.5" rx="54" ry="36" fill={PILL.cheek} />
        <circle cx="-119.5" cy="-213" r="38" fill={PILL.line} />
        <circle cx="119.5" cy="-213" r="38" fill={PILL.line} />
        <path d="M-49-155Q0-103 49-155" fill="none" stroke={PILL.line} strokeWidth="28" strokeLinecap="round" />
      </g>
    </svg>
  );
}

export function RxPaperIllustration({ className }) {
  return (
    <svg viewBox="0 0 88 88" className={className} aria-hidden>
      <path d="M8 20V12a4 4 0 0 1 4-4H20M68 8H76a4 4 0 0 1 4 4V20M80 68V76a4 4 0 0 1-4 4H68M20 80H12a4 4 0 0 1-4-4V68" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" className="fill-none stroke-brand" />
      <path d="M26 14H56L66 24V70a4 4 0 0 1-4 4H26a4 4 0 0 1-4-4V18a4 4 0 0 1 4-4Z" strokeWidth="2.5" strokeLinejoin="round" className="fill-surface stroke-brand-active" />
      <path d="M56 14V20a4 4 0 0 0 4 4H66Z" strokeWidth="2.5" strokeLinejoin="round" className="fill-mark stroke-brand-active" />
      <rect x="28" y="21" width="20" height="6" rx="3" className="fill-brand" />
      <path d="M28 36H58M28 44H52" strokeWidth="2" strokeLinecap="round" opacity=".3" className="fill-none stroke-brand-active" />
      <circle cx="30" cy="53" r="2.5" className="fill-terra" />
      <path d="M36 53H58" strokeWidth="2" strokeLinecap="round" opacity=".3" className="fill-none stroke-brand-active" />
      <circle cx="30" cy="62" r="2.5" className="fill-terra" />
      <path d="M36 62H46" strokeWidth="2" strokeLinecap="round" opacity=".3" className="fill-none stroke-brand-active" />
      <circle cx="57" cy="64" r="5.5" strokeWidth="2" className="fill-none stroke-terra" />
      <circle cx="57" cy="64" r="2.2" className="fill-terra" />
      <path d="M30 44H8M80 44H66" strokeWidth="1.6" strokeLinecap="round" strokeDasharray="2 4" opacity=".55" className="fill-none stroke-brand" />
    </svg>
  );
}
