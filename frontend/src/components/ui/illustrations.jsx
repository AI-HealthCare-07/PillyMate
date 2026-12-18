export function MascotIllustration({ className }) {
  return (
    <svg viewBox="0 0 88 88" className={className} aria-hidden>
      <ellipse cx="44" cy="84.5" rx="13" ry="1.8" opacity=".12" className="fill-brand-active" />
      <path d="M26 42V22a18 18 0 0 1 36 0v20z" className="fill-brand" />
      <path d="M26 42h36v20a18 18 0 0 1-36 0z" className="fill-mark" />
      <path d="M26 42h36" strokeWidth="2" className="fill-none stroke-brand-active" />
      <rect x="26" y="4" width="36" height="76" rx="18" strokeWidth="2.5" className="fill-none stroke-brand-active" />
      <path d="M32.5 14.5c-1.6 2.4-2.4 5.4-2.4 9" strokeWidth="2.6" strokeLinecap="round" opacity=".35" className="fill-none stroke-surface" />
      <ellipse cx="38.5" cy="52" rx="2.4" ry="3" className="fill-ink" />
      <ellipse cx="49.5" cy="52" rx="2.4" ry="3" className="fill-ink" />
      <circle cx="39.3" cy="50.9" r=".8" className="fill-surface" />
      <circle cx="50.3" cy="50.9" r=".8" className="fill-surface" />
      <ellipse cx="33.5" cy="58.5" rx="3.2" ry="2" opacity=".45" className="fill-terra" />
      <ellipse cx="54.5" cy="58.5" rx="3.2" ry="2" opacity=".45" className="fill-terra" />
      <path d="M40.5 58.5c1.6 2.6 5.4 2.6 7 0" strokeWidth="2" strokeLinecap="round" className="fill-none stroke-ink" />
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
