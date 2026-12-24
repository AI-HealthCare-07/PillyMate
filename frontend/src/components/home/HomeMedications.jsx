import { AlertTriangle, Home, Pill, Plus } from 'lucide-react';
import { allergyWarningOf } from './AllergyWarnings.jsx';

/** 칩은 32px로 보이고 위아래 여백까지 44px로 눌려요. 긴 이름은 줄여 보여 주고 전체는 창과 마우스 설명에서 봐요. */
const CHIP_BUTTON = 'group flex h-11 min-w-11 max-w-full items-center rounded-pill';
const CHIP = 'flex h-8 min-w-0 items-center gap-1 rounded-pill px-2.5 text-12 font-semibold ring-1 ring-inset';

function MedicationChip({ med, today, warning, onOpen }) {
  const unknown = med.ingredient_known === false;
  const endedToday = med.ended_on === today;
  // 오늘까지 쓰는 약은 흐리게 보여서, 끝낸 처리가 칩에도 드러나요.
  const tone = warning
    ? 'bg-danger-soft text-danger ring-danger/30'
    : unknown ? 'bg-mark-soft text-mark-ink ring-mark' : endedToday ? 'bg-surface text-muted ring-line' : 'bg-paper text-ink ring-line';
  const Icon = warning || unknown ? AlertTriangle : Pill;
  // 상태는 칩에 글자로 적지 않고 색과 아이콘으로 보여 줘요. 마우스 설명과 화면 낭독에는 글자로 남겨요.
  const states = [warning && '알레르기 주의', unknown && '다시 고르기 필요', endedToday && '오늘까지'].filter(Boolean).join(', ');
  // 읽어 주는 이름과 마우스 설명을 같게 두어야 화면 낭독이 두 번 읽지 않아요.
  const label = states ? `${med.name} (${states})` : med.name;

  return (
    <li className="min-w-0 max-w-full">
      <button type="button" onClick={() => onOpen(med)} title={label} aria-label={label} aria-haspopup="dialog" className={CHIP_BUTTON}>
        <span className={`${CHIP} ${tone} group-hover:underline`}>
          <Icon size={14} className="shrink-0" aria-hidden />
          <span className="max-w-[100px] truncate min-[390px]:max-w-[115px]">{med.name}</span>
        </span>
      </button>
    </li>
  );
}

/** 홈: 처방전 없이 집에서 함께 쓰는 약을 칩으로 보여 줘요. 더하기와 수정 창은 HomeMedicationDialog가 맡아요. */
export function HomeMedications({ medications, today, allergyCheck, onOpen }) {
  const { items, failed, error } = medications;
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
      {/* 줄 사이는 누르는 영역(44px)끼리 맞닿게 두어 칩 사이가 12px로 보여요. */}
      <ul className="-my-1.5 flex flex-wrap gap-x-1.5">
        {active?.map((med) => (
          <MedicationChip
            key={med.home_medication_id}
            med={med}
            today={today}
            warning={allergyWarningOf(allergyCheck, { homeMedicationId: med.home_medication_id })}
            onOpen={onOpen}
          />
        ))}
        <li>
          <button type="button" onClick={() => onOpen()} aria-haspopup="dialog" className={CHIP_BUTTON}>
            <span className={`${CHIP} text-brand ring-line group-hover:bg-paper`}>
              <Plus size={14} className="shrink-0" aria-hidden />쓰는 약 더하기
            </span>
          </button>
        </li>
      </ul>
      {error && <p role="alert" className="text-13 text-danger">{error}</p>}
    </section>
  );
}
