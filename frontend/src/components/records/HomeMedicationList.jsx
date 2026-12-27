import { Pill, X } from 'lucide-react';
import { homeMedicationTitle } from '../../data/medicationSpans.js';

/** 달력 아래에서 한 번에 한 약의 기간을 골라 봐요. */
export function HomeMedicationList({ meds, selectedId, onSelect }) {
  if (!meds.length) return null;

  return (
    <section className="flex flex-col gap-3 rounded-2xl border border-line bg-surface p-4 shadow-card">
      <h2 className="text-17 font-bold text-ink">{homeMedicationTitle(meds)}</h2>
      <ul className="flex flex-col gap-2">
        {meds.map(({ id, name, period, tone }) => {
          const on = id === selectedId;
          return (
            <li key={id}>
              <button
                type="button"
                aria-pressed={on}
                onClick={() => onSelect(id)}
                className={`flex min-h-16 w-full items-center gap-3 rounded-xl border px-3 py-2 text-left transition-colors ${
                  on ? `${tone.border} ${tone.soft}` : 'border-transparent bg-paper hover:border-edge'
                }`}
              >
                <span className={`inline-flex size-10 shrink-0 items-center justify-center rounded-lg ${on ? 'bg-surface' : tone.soft}`}>
                  <Pill size={20} className={tone.icon} aria-hidden />
                </span>
                <span className="flex min-w-0 flex-col">
                  <span className="break-words text-15 font-bold text-ink">{name}</span>
                  <span className="text-13 text-muted">{period}</span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/** 고른 약의 이름과 기간을 달력 위에서도 확인해요. */
export function HomeMedicationBanner({ med, onClose }) {
  const { name, period, tone } = med;
  return (
    <div className={`mx-3 mb-2 flex min-h-12 items-center gap-2 rounded-full border pl-3 ${tone.soft} ${tone.border}`}>
      <Pill size={16} className={`shrink-0 ${tone.icon}`} aria-hidden />
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-2 py-1">
        <span className="truncate text-14 font-bold text-ink" title={name}>{name}</span>
        <span className="text-12 text-muted">{period}</span>
      </div>
      <button
        type="button"
        onClick={onClose}
        aria-label="집 약 기간 표시 닫기"
        className="inline-flex size-11 shrink-0 items-center justify-center rounded-full text-muted hover:text-ink"
      >
        <X size={16} aria-hidden />
      </button>
    </div>
  );
}
