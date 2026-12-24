import { AlertTriangle, Home, Pill, Plus, X } from 'lucide-react';
import { allergyWarningOf } from './AllergyWarnings.jsx';

function MedicationChip({ med, today, warning, onOpen, onRemove }) {
  const unknown = med.ingredient_known === false;
  const tone = warning
    ? 'bg-danger-soft text-danger ring-danger/30'
    : unknown ? 'bg-mark-soft text-mark-ink ring-mark' : 'bg-paper text-ink ring-line';
  const Icon = warning || unknown ? AlertTriangle : Pill;

  // 칩은 36px로 보이고, 이름과 지우기 버튼은 위아래 여백까지 각각 44px로 눌려요.
  return (
    <li className={`my-1 flex h-9 min-w-0 max-w-full items-center rounded-pill ring-1 ring-inset ${tone}`}>
      <button
        type="button"
        onClick={() => onOpen(med)}
        title={med.name}
        className="flex h-11 min-w-11 items-center gap-1 rounded-pill pl-2.5 text-13 font-semibold hover:underline"
      >
        <Icon size={16} className="shrink-0" aria-hidden />
        {warning && <span className="sr-only">알레르기 주의 </span>}
        <span className="truncate">{med.name}</span>
        {unknown && <span className="shrink-0 text-12">다시 고르기</span>}
        {med.ended_on === today && <span className="shrink-0 text-12">오늘까지</span>}
      </button>
      <button
        type="button"
        onClick={() => onRemove(med)}
        aria-label={`${med.name} 그만 쓰기 또는 지우기`}
        className="flex size-11 shrink-0 items-center justify-center rounded-pill"
      >
        <X size={16} aria-hidden />
      </button>
    </li>
  );
}

/** 홈: 처방전 없이 집에서 함께 쓰는 약을 칩으로 보여 줘요. 더하기와 수정 창은 HomeMedicationDialog가 맡아요. */
export function HomeMedications({ medications, today, allergyCheck, onOpen }) {
  const { items, failed, error, confirm } = medications;
  if (!items && !failed) return null;
  const active = items?.filter((m) => m.active);

  return (
    <section className="flex min-w-0 flex-col gap-3 rounded-2xl border border-line bg-surface p-4 shadow-lift xl:p-5" aria-labelledby="home-meds-title">
      <div className="flex items-center gap-3.5">
        <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-sunk text-ink" aria-hidden>
          <Home size={22} strokeWidth={1.75} />
        </span>
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <h2 id="home-meds-title" className="flex flex-wrap items-center gap-x-2 text-16 font-bold">
            집에서 함께 쓰는 약
            {active && <span className="rounded-pill bg-sunk px-2 py-0.5 text-13">{active.length}<span className="sr-only">개</span></span>}
          </h2>
          <p className="text-13 text-muted">처방전 없이 먹이거나 바르는 상비약, 영양제</p>
        </div>
      </div>
      {failed && <p role="status" className="text-13 text-muted">집에서 쓰는 약을 불러오지 못했어요. 잠시 뒤 다시 불러올게요.</p>}
      <ul className="-my-1 flex flex-wrap gap-x-2">
        {active?.map((med) => (
          <MedicationChip
            key={med.home_medication_id}
            med={med}
            today={today}
            warning={allergyWarningOf(allergyCheck, { homeMedicationId: med.home_medication_id })}
            onOpen={onOpen}
            onRemove={confirm}
          />
        ))}
        <li>
          <button type="button" onClick={() => onOpen()} className="flex h-11 items-center rounded-pill text-14 font-semibold text-brand">
            <span className="flex h-9 items-center gap-1 rounded-pill border border-line px-3 hover:bg-paper">
              <Plus size={16} aria-hidden />쓰는 약 더하기
            </span>
          </button>
        </li>
      </ul>
      {error && <p role="alert" className="text-13 text-danger">{error}</p>}
    </section>
  );
}
