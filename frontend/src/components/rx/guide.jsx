import { useId, useRef, useState } from 'react';
import { AlertTriangle, Bell, BellOff, Check, ChevronDown, Clock, ExternalLink, FileText, Info, Moon, Stethoscope, Sun, Sunrise, Sunset } from 'lucide-react';
import { Avatar, Switch } from '../ui/misc.jsx';
import { StackCarousel } from '../ui/StackCarousel.jsx';
import { GenderMark } from '../child/gender.jsx';
import { NO_ALARM_SLOTS, dateParts, fromKey, hhmm, todayKey } from '../../state/records.jsx';

const H2 = ({ children }) => <h2 className="text-18 font-bold lg:text-20">{children}</h2>;

/** 가이드의 흰 카드. 안에 아무것도 그려지지 않으면 카드도 숨겨요. */
export const GUIDE_CARD = 'flex min-w-0 flex-col gap-7 rounded-2xl border border-line bg-surface p-5 shadow-lift empty:hidden lg:p-6';

/** 카드 안의 한 묶음. 제목 아래 가는 줄을 긋고 내용을 둬요. */
const CardSection = ({ title, children }) => (
  <section className="flex flex-col gap-3.5">
    <H2>{title}</H2>
    <div className="border-t border-line pt-4">{children}</div>
  </section>
);

/** '아침·점심·저녁'처럼 서버가 가운뎃점으로 이은 짧은 이름표를 쉼표로 보여요. 안내 문장(원문 인용)에는 쓰지 않아요. */
const withCommas = (label) => String(label ?? '').replace(/\s*·\s*/g, ', ');

export function GuideTitle({ childName, disease, hospital, date, large }) {
  return (
    <div className="flex flex-col gap-1.5">
      <h1 className={`font-bold ${large ? 'text-24 lg:text-32' : 'text-24'}`}>{childName}의 복약 가이드</h1>
      <p className="text-14 text-muted">{disease}, {date} {hospital} 처방</p>
    </div>
  );
}

/** 지금 먹는 처방이면 오늘이 며칠째인지(시작일이 1일째) */
export const courseDay = (active) => (active ? Math.round((fromKey(todayKey()) - fromKey(active.start)) / 86400000) + 1 : 0);

/** 가이드 제목 옆 상태 — 복용 중·끝, 병명 확인 전, 기본 안내. 목록 카드와 가이드 화면의 머리가 같이 써요. */
export function GuideBadges({ guide: g, active, ended }) {
  return (
    <>
      {active ? (
        <span className="rounded-pill bg-brand-soft px-2 py-0.5 text-12 font-semibold text-brand">복용 중, {courseDay(active)}일째</span>
      ) : (
        ended && <span className="rounded-pill bg-sunk px-2 py-0.5 text-12 font-semibold text-muted">복용 끝</span>
      )}
      {/* 병명 없이 만든 가이드 — 제목이 '처방전 기록'·'약봉투 기록'이라 병명을 모르는 상태인지 따로 보여요 */}
      {(g.lifeScope === 'unknown' || g.lifeScope === 'symptom') && (
        <span className="rounded-pill bg-sunk px-2 py-0.5 text-12 font-semibold text-muted">병명 확인 전</span>
      )}
      {/* AI 설명 없이 처방 내용과 기본 주의만 담은 가이드(서버 status 'fallback') */}
      {g.serverStatus === 'fallback' && (
        <span className="rounded-pill bg-mark-soft px-2 py-0.5 text-12 font-semibold text-mark-ink">기본 안내</span>
      )}
    </>
  );
}

/**
 * 처방 정보 — 아이, 병명, 복용 중·복용 끝, 날짜·병원·약 개수.
 * 기록의 가이드 탭 카드와 /guide의 맨 위 카드가 같이 써요. 감싸는 요소(버튼·div)는 쓰는 쪽이 정해요.
 * titleAs: 병명 글자의 태그(가이드 화면에서는 h1)
 */
export function GuideSummary({ guide: g, child, active, ended, titleAs: Title = 'span' }) {
  const p = dateParts(g.date);
  const medCount = g.howTo.length;
  return (
    <>
      <Avatar name={child.name} gender={child.gender} size={40} />
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <Title className="text-17 font-bold lg:text-18">{g.title}</Title>
          <GuideBadges guide={g} active={active} ended={ended} />
        </span>
        <span className="text-13 text-muted lg:text-14">
          {child.name}
          <GenderMark gender={child.gender} size={12} className="ml-0.5 inline-block align-[-1px]" />, {p.month}월 {p.day}일, {g.hospital}{medCount ? `, 약 ${medCount}개` : ''}
        </span>
      </span>
    </>
  );
}

/**
 * 복약 알림 줄 — 켜짐·꺼짐, 설정된 시간, 시간 바꾸기, 켜고 끄기.
 * 기록의 가이드 카드와 /guide 맨 위 카드가 같이 써요. 끈 뒤에도 정해 둔 시간은 그대로 남아요.
 */
export function AlarmBar({ on, onChange, times, onEditTimes, label, canEdit = true }) {
  return (
    <div className="flex items-center gap-2.5 border-t border-line py-1.5 pl-5 pr-4 lg:pl-6 lg:pr-5">
      {on ? (
        <Bell size={17} strokeWidth={1.75} className="shrink-0 text-brand" aria-hidden />
      ) : (
        <BellOff size={17} strokeWidth={1.75} className="shrink-0 text-faint" aria-hidden />
      )}
      <span className="flex min-w-0 flex-1 flex-col">
        <span className={`text-14 ${on ? 'font-medium text-ink' : 'text-muted'}`}>
          {on ? '복약 알림 켜짐' : '복약 알림 꺼짐'}
        </span>
        <span className="text-12 tabular-nums text-muted">{times.join(', ')}</span>
      </span>
      {canEdit && (
        <>
          <button
            type="button"
            onClick={onEditTimes}
            aria-label={`${label} 알림 시간 설정`}
            className="inline-flex min-h-11 shrink-0 items-center gap-1 rounded-md px-2.5 text-13 font-semibold text-brand hover:bg-brand-soft"
          >
            <Clock size={14} strokeWidth={2} aria-hidden />시간
          </button>
          <Switch checked={on} onChange={onChange} aria-label={`${label} 복약 알림`} />
        </>
      )}
      {!canEdit && <span className="text-12 text-muted">주보호자만 변경 가능</span>}
    </div>
  );
}

const SLOT_ICON = { 아침: Sunrise, 점심: Sun, 저녁: Sunset, '자기 전': Moon };
const COLS = { 1: 'grid-cols-1', 2: 'grid-cols-2', 3: 'grid-cols-3', 4: 'grid-cols-4' };

/**
 * 하루 복약 일정 — 먹는 때(아침·점심·저녁·자기 전)를 같은 크기 탭으로 놓고, 고른 때의 약만 아래에 보여요.
 * 탭의 시간은 이 처방에 저장된 알림 시간(timeOf)이라, 알림 시간을 바꾸면 같이 바뀌어요.
 * 알림을 보내지 않는 때(자기 전)는 '알림 없음'으로 보여요. 필요할 때 쓰는 약은 카드 맨 아래에 둬요.
 */
export function Schedule({ schedule, asNeeded, asNeededMeds, timeOf }) {
  const baseId = useId();
  const [picked, setPicked] = useState(0);
  const tabs = useRef([]);
  const index = Math.min(picked, schedule.length - 1);
  const current = schedule[index];
  const move = (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    let next = step === undefined ? null : (index + step + schedule.length) % schedule.length;
    if (e.key === 'Home') next = 0;
    if (e.key === 'End') next = schedule.length - 1;
    if (next === null) return;
    e.preventDefault();
    setPicked(next);
    tabs.current[next]?.focus();
  };

  return (
    <section className={`${GUIDE_CARD} !gap-3.5`}>
      <H2>하루 복약 일정</H2>
      <div role="tablist" aria-label="먹는 때" onKeyDown={move} className={`grid gap-1 rounded-xl bg-quiet p-1 ${COLS[schedule.length] ?? 'grid-cols-4'}`}>
        {schedule.map(({ slot, items }, j) => {
          const on = j === index;
          const Icon = SLOT_ICON[slot] ?? Clock;
          const time = NO_ALARM_SLOTS.includes(slot) ? null : timeOf?.(slot);
          return (
            <button
              key={slot}
              ref={(el) => { tabs.current[j] = el; }}
              type="button"
              role="tab"
              id={`${baseId}-tab-${j}`}
              aria-selected={on}
              aria-controls={`${baseId}-panel`}
              tabIndex={on ? 0 : -1}
              onClick={() => setPicked(j)}
              className={`flex min-h-[96px] min-w-0 flex-col items-center justify-center gap-0.5 rounded-lg px-1 py-2.5 text-center transition-colors ${on ? 'bg-brand text-on-brand' : 'text-ink hover:bg-surface/70'}`}
            >
              <Icon size={20} strokeWidth={1.75} className={on ? 'text-on-brand' : 'text-brand'} aria-hidden />
              <span className="text-15 font-semibold">{slot}</span>
              <span className={`text-13 tabular-nums ${on ? 'text-on-brand/85' : 'text-muted'}`}>{time ? hhmm(time) : '알림 없음'}</span>
              <span className={`text-12 ${on ? 'text-on-brand/85' : 'text-muted'}`}>약 {items.length}개</span>
            </button>
          );
        })}
      </div>
      {current && (
        <ul
          id={`${baseId}-panel`}
          role="tabpanel"
          aria-labelledby={`${baseId}-tab-${index}`}
          className="flex flex-col divide-y divide-line border-t border-line"
        >
          {current.items.map(([name, dose]) => (
            <li key={name} className="flex min-h-[52px] items-center justify-between gap-4 py-3 last:pb-0">
              <span className="min-w-0 flex-1 break-words text-15 font-medium">{name}</span>
              <span className="shrink-0 text-15 tabular-nums text-muted">{dose}</span>
            </li>
          ))}
        </ul>
      )}
      {asNeededMeds?.length ? <div className="border-t border-line pt-4"><AsNeededMeds meds={asNeededMeds} /></div> : asNeeded && (
        <p className="flex items-start gap-2.5 rounded-lg bg-sunk/60 px-4 py-3 text-14">
          <Clock size={20} strokeWidth={1.75} className="shrink-0 text-muted" aria-hidden />
          {asNeeded}
        </p>
      )}
    </section>
  );
}

/**
 * 약별 복용법 표에 넣을 값 — 가이드에 처방전 값(dose·perDay·days·timing)이 있으면 그대로 쓰고,
 * 없는 예전 가이드는 복약 일정(약 이름이 같거나 '이름 ' 으로 시작하는 한 가지)과 건강기록의 기간에서만 가져와요.
 * 어디에도 없으면 비워 둬요(지어내지 않아요). 원래 약 이름·처방 데이터는 바꾸지 않아요.
 */
function medFacts(m, schedule, asNeededText, visitMeds) {
  const slots = [];
  let dose = '';
  let days = '';
  for (const { slot, items } of schedule) {
    const hits = items.filter(([name]) => name === m.name || m.name.startsWith(`${name} `));
    if (hits.length !== 1) continue;
    slots.push(slot);
    dose ||= hits[0][1] ?? '';
    // 기간은 화면에서 만든 일정이면 숫자(5), 서버 가이드 일정이면 이미 '5일'이에요. 숫자일 때만 '일'을 붙여요.
    const itemDays = hits[0][2];
    if (!days && itemDays) days = /^\d+$/.test(String(itemDays)) ? `${itemDays}일` : String(itemDays);
  }
  const visitDays = visitMeds?.find((v) => v.name === m.name || m.name.startsWith(`${v.name} `))?.days ?? '';
  const structured = 'dose' in m;
  const asNeeded = structured ? !!m.asNeeded : !slots.length && !!asNeededText?.includes(m.name.split(' ')[0]);
  return {
    dose: structured ? m.dose : dose,
    perDay: structured ? m.perDay : slots.length ? `${slots.length}번` : '',
    days: structured ? m.days : days || visitDays,
    // 용법: 처방전 값이 있으면 그 값, 없으면 일정에 들어간 때(아침·점심…)
    timing: structured ? m.timing : slots.join('·'),
    asNeeded,
  };
}

// 바르는 약 제형 (가이드 dosage_form). 이 약은 1회 양 대신 '바르는 양'이라고 불러요.
const SKIN_FORMS = new Set(['크림', '연고', '로션']);

/** 약별 복용법 — 약이 여러 개면 카드를 넘겨 봐요. 기록의 데스크톱 본문에서는 두 장씩 나란히 펼쳐요. */
export function HowTo({ items, schedule = [], asNeeded, visitMeds, columns = false }) {
  const card = (m, i = 0) => <HowToCard key={`${i}-${m.name}`} m={m} facts={medFacts(m, schedule, asNeeded, visitMeds)} />;
  if (items.length <= 1 || columns) {
    return (
      <section className="flex flex-col gap-3">
        <H2>약별 복용법</H2>
        {items.length === 1 && card(items[0])}
        {items.length > 1 && (
          <div className="grid grid-cols-2 gap-3">
            {items.map(card)}
          </div>
        )}
      </section>
    );
  }

  // 줄인 이름이 겹칠 때만 전체 이름을 보여요.
  const names = items.map((m) => medShort(m.name));
  const cards = items.map((m, i) => {
    const short = names[i];
    const full = names.indexOf(short) !== names.lastIndexOf(short);
    return {
      key: `${i}-${m.name}`,
      label: m.pharmacistCheck ? `${m.name}, 약사 확인` : m.name,
      tab: (
        <>
          <span className="min-w-0 max-w-full [overflow-wrap:anywhere]">{full ? m.name : short}</span>
          {m.pharmacistCheck && (
            <span className="inline-flex items-center gap-1 text-12 text-mark-ink">
              <Info size={15} aria-hidden />약사 확인
            </span>
          )}
        </>
      ),
      renderCard: () => card(m),
    };
  });
  return (
    <StackCarousel
      variant="guide"
      items={cards}
      label="약별 복용법"
      itemLabel="약"
      renderHeading={(index) => (
        <div className="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-2">
          <H2>약별 복용법</H2>
          <span aria-live="polite" aria-atomic="true" className="whitespace-nowrap text-13 font-semibold tabular-nums text-muted">
            {index + 1} / {items.length}<span className="sr-only">, {items[index].name}</span>
          </span>
        </div>
      )}
    />
  );
}

function HowToCard({ m, facts: f }) {
  // 칸 이름은 확인 화면(meds.jsx)과 같게 '1회 양', 바르는 약은 '바르는 양'으로 써요.
  const cells = [[SKIN_FORMS.has(m.form) ? '바르는 양' : '1회 양', f.dose], ['하루', f.perDay], ['기간', f.days]];
  return (
    <article className="flex min-w-0 flex-col gap-3 rounded-2xl bg-surface p-5 shadow-lift ring-1 ring-inset ring-line [overflow-wrap:anywhere]">
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <h3 className="break-words text-16 font-bold">{m.name}</h3>
          {/* 출처 안내 — 식약처 허가 원문 요약으로 설명한 약. 경고가 아니라서 테두리만 있는 작은 회색 배지 */}
          {m.sourceNote && (
            <span title={m.sourceNote} className="inline-flex items-center gap-1 rounded-pill border border-line px-2 py-0.5 text-12 text-muted">
              <FileText size={12} strokeWidth={2} aria-hidden />
              식약처 허가정보<span className="sr-only">: {m.sourceNote}</span>
            </span>
          )}
        </div>
        {(f.asNeeded || f.timing) && (
          <p className="flex flex-wrap gap-1.5">
            {f.asNeeded && (
              <span className="rounded-pill bg-mark-soft px-2.5 py-0.5 text-12 font-semibold text-terra-ink">필요할 때</span>
            )}
            {f.timing && (
              <span className="rounded-pill bg-brand-soft px-2.5 py-0.5 text-12 font-semibold text-brand">
                <span className="sr-only">용법: </span>{withCommas(f.timing)}
              </span>
            )}
          </p>
        )}
      </div>
      <dl className="grid grid-cols-3 divide-x divide-line border-y border-line py-3">
        {cells.map(([k, v]) => (
          <div key={k} className="flex min-w-0 flex-col gap-0.5 px-3 first:pl-0">
            <dt className="text-12 text-muted">{k}</dt>
            <dd className="break-words text-15 font-semibold">{v || <><span className="text-muted" aria-hidden>—</span><span className="sr-only">정보 없음</span></>}</dd>
          </div>
        ))}
      </dl>
      {m.steps?.length ? <MedDetail m={m} /> : (
        <>
          <p className="text-15">{m.how}</p>
          {m.note && <p className="text-14 text-muted">{m.note}</p>}
        </>
      )}
    </article>
  );
}

/**
 * 서버(AI-2) 가이드의 약 설명 — 어떤 약인지, 먹이는(쓰는) 법, 주의할 점, 흔한 부작용, 보관, 약사 확인.
 * 숫자(양·횟수·기간)는 위 표에만 두고, 여기서는 설명만 보여요.
 */
function MedDetail({ m }) {
  const external = m.route === '외용' || m.route === 'EXTERNAL';
  const Row = ({ label, children }) => (
    <div className="flex flex-col gap-1">
      <p className="text-13 font-semibold text-muted">{label}</p>
      {children}
    </div>
  );
  const List = ({ items }) => (
    <ul className="flex flex-col gap-1.5">
      {items.map((t) => (
        <li key={t} className="flex items-start gap-2 text-15">
          <span aria-hidden className="mt-[9px] size-[5px] shrink-0 rounded-full bg-brand" />
          {t}
        </li>
      ))}
    </ul>
  );
  return (
    <div className="flex flex-col gap-3.5">
      {m.purpose && <p className="text-15 font-medium">{m.purpose}</p>}
      {/* 출처 안내 — 이름 옆 배지의 설명(title)은 휴대폰에서 보이지 않아서, 자세히 보기에 글로도 둬요. 경고가 아니라 회색 글 */}
      {m.sourceNote && (
        <p className="flex items-start gap-2 text-13 text-muted">
          <FileText size={14} strokeWidth={2} className="mt-0.5 shrink-0" aria-hidden />
          <span>{m.sourceNote}</span>
        </p>
      )}
      {m.pharmacistCheck && (
        <p className="flex items-start gap-2 rounded-lg bg-mark-soft px-3 py-2.5 text-14 text-terra-ink">
          <Info size={18} strokeWidth={2} className="mt-0.5 shrink-0" aria-hidden />
          <span><b>약사에게 확인해 주세요.</b> {m.pharmacistCheck}</span>
        </p>
      )}
      <Row label={external ? '이렇게 써요' : '이렇게 먹여요'}><List items={m.steps} /></Row>
      {m.cautions?.length > 0 && <Row label="주의할 점"><List items={m.cautions} /></Row>}
      {m.sideEffects?.length > 0 && (
        <Row label="흔한 부작용"><p className="text-15">{m.sideEffects.join(', ')}</p></Row>
      )}
      {m.storage && <Row label="보관"><p className="text-15">{m.storage}</p></Row>}
    </div>
  );
}

export function LifeTips({ items }) {
  return (
    <section className="flex flex-col gap-2.5">
      <H2>생활 습관</H2>
      <ul className="flex flex-col gap-2.5">
        {items.map((l) => (
          <li key={l} className="flex items-start gap-2.5 text-15">
            <Check size={20} strokeWidth={2.25} className="mt-0.5 shrink-0 text-brand" aria-hidden />
            {l}
          </li>
        ))}
      </ul>
    </section>
  );
}

/**
 * 위험 신호를 서버가 붙인 앞머리('바로 응급실: ', '진료 필요: ')로 나눠요. 문장은 앞머리만 떼고 그대로 써요.
 * 앞머리가 없는 예전 가이드 문장은 '병원에 가세요' 한 묶음으로 둬요.
 */
const DANGER_GROUPS = [
  { prefix: '바로 응급실:', title: '바로 응급실로', tone: 'border-danger/25 bg-danger-soft text-danger', dot: 'bg-danger' },
  { prefix: '진료 필요:', title: '병원 진료', tone: 'border-mark-ink/20 bg-mark-soft text-mark-ink', dot: 'bg-mark-ink' },
];
export function splitDanger(items) {
  const groups = DANGER_GROUPS.map((g) => ({ ...g, items: [] }));
  const rest = [];
  for (const text of items) {
    const g = groups.find((x) => text.startsWith(x.prefix));
    if (g) g.items.push(text.slice(g.prefix.length).trim());
    else rest.push(text);
  }
  return { groups: groups.filter((g) => g.items.length), rest };
}

/** 위험 신호 — '바로 응급실'과 '진료 필요'를 나눠 보여요. 기록의 넓은 본문에선 두 묶음을 나란히 놓아요. */
export function DangerSignals({ items, careAccess = [], careLinks = [], columns = false }) {
  const titleId = useId();
  const { groups, rest } = splitDanger(items);
  const DotList = ({ list, dot }) => (
    <ul className="flex flex-col gap-2">
      {list.map((l) => (
        <li key={l} className="flex items-start gap-2 text-15 text-ink">
          <span aria-hidden className={`mt-[9px] size-[5px] shrink-0 rounded-full ${dot}`} />
          {l}
        </li>
      ))}
    </ul>
  );
  return (
    <section className="flex flex-col gap-3" aria-labelledby={titleId}>
      <h2 id={titleId} className="flex items-center gap-2 text-17 font-bold text-danger">
        <AlertTriangle size={21} strokeWidth={2} className="shrink-0" aria-hidden />
        이럴 땐 바로 병원에 가세요
      </h2>
      {groups.length > 0 && (
        <div className={columns && groups.length > 1 ? 'grid grid-cols-2 gap-3' : 'flex flex-col gap-2.5'}>
          {groups.map((g) => (
            <div key={g.prefix} className={`flex flex-col gap-2 rounded-xl border p-4 ${g.tone}`}>
              <h3 className="text-15 font-bold">{g.title}</h3>
              <DotList list={g.items} dot={g.dot} />
            </div>
          ))}
        </div>
      )}
      {rest.length > 0 && (
        <div className="rounded-xl border border-danger/25 bg-danger-soft p-4">
          <DotList list={rest} dot="bg-danger" />
        </div>
      )}
      {/* 밤·주말·공휴일에 어디로 갈지와 달빛어린이병원 설명 (서버 careAccess, 질병관리청 「소아 발열 대처법」).
          첫 문장은 안내, 그다음은 설명이라 작게 보여요. 링크는 응급의료포털(E-Gen)로 새 창을 열어요 — 앱은 위치를 받지 않아요. */}
      {(careAccess.length > 0 || careLinks.length > 0) && (
        <div className="flex flex-col gap-2 rounded-xl border border-line bg-surface px-4 py-3">
          {careAccess.map((t, i) => (
            <p key={t} className={i === 0 ? 'text-14 text-ink' : 'text-13 text-muted'}>{t}</p>
          ))}
          {careLinks.map((l) => (
            <a
              key={l.url}
              href={l.url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-h-11 items-center gap-1.5 self-start rounded-md border border-line bg-surface px-3 py-2 text-14 font-semibold text-brand hover:bg-paper"
            >
              {l.label}
              <ExternalLink size={15} strokeWidth={2} aria-hidden />
              <span className="sr-only">(새 창)</span>
            </a>
          ))}
        </div>
      )}
    </section>
  );
}

/**
 * 가이드 탭 — [복약 안내] / [생활 안내]. 고른 탭의 내용만 보여요. 좌우 화살표·Home·End로도 옮겨 가요.
 * tabs: [{ key, label, panel }]
 */
export function GuideTabs({ tabs, embedded = false }) {
  const baseId = useId();
  const [picked, setPicked] = useState(tabs[0]?.key);
  const refs = useRef({});
  const index = Math.max(0, tabs.findIndex((t) => t.key === picked));
  const move = (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    let next = step === undefined ? null : (index + step + tabs.length) % tabs.length;
    if (e.key === 'Home') next = 0;
    if (e.key === 'End') next = tabs.length - 1;
    if (next === null) return;
    e.preventDefault();
    pick(tabs[next].key);
    refs.current[tabs[next].key]?.focus();
  };
  const current = tabs[index];
  const panelRef = useRef(null);
  // 아래로 내려 읽다가 탭을 바꾸면 새 탭의 처음부터 보이게 올려요(이미 처음이 보이면 그대로).
  const pick = (key) => {
    setPicked(key);
    const target = panelRef.current;
    if (target && target.getBoundingClientRect().top < 110) {
      const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      target.scrollIntoView({ block: 'start', behavior: reduce ? 'instant' : 'auto' });
    }
  };
  const listClass = 'sticky top-14 z-20 -mx-5 flex border-b border-line bg-paper/95 px-5 backdrop-blur lg:static lg:mx-0 lg:bg-transparent lg:px-0 lg:backdrop-blur-none';
  return (
    <div className={`flex flex-col ${embedded ? 'gap-4' : 'gap-6 lg:gap-8'}`}>
      <div role="tablist" aria-label="가이드 내용" onKeyDown={move} className={listClass}>
        {tabs.map((t) => {
          const on = t.key === current.key;
          return (
            <button
              key={t.key}
              ref={(el) => { refs.current[t.key] = el; }}
              type="button"
              role="tab"
              id={`${baseId}-tab-${t.key}`}
              aria-selected={on}
              aria-controls={`${baseId}-panel`}
              tabIndex={on ? 0 : -1}
              onClick={() => pick(t.key)}
              className={`-mb-px min-h-12 flex-1 border-b-2 text-16 transition-colors lg:flex-none lg:px-6 ${on ? 'border-brand font-bold text-brand' : 'border-transparent font-medium text-muted hover:text-ink'}`}
            >
              {t.label}
            </button>
          );
        })}
      </div>
      {/* 탭이 위에 붙을 때는 상단 바와 탭 높이만큼 자리를 비워요. */}
      <div ref={panelRef} id={`${baseId}-panel`} role="tabpanel" aria-labelledby={`${baseId}-tab-${current.key}`}
        className={`flex scroll-mt-[120px] flex-col [--guide-top:104px] ${embedded ? 'gap-4' : 'gap-8 lg:scroll-mt-8 lg:gap-10'}`}>
        {current.panel}
      </div>
    </div>
  );
}

/**
 * 한눈에 보기 — 가이드 맨 위 처방 카드 안. AI가 쓴 요약 문단 대신 가이드에 있는 값으로만 짧게 정리해요.
 * 매일 먹는 약: 이름, 1회 양, 먹는 때(없으면 하루 횟수), 기간
 * 필요할 때만: 이름, 1회 양, 간격, 하루 최대 횟수 (처방값)
 * 신경 쓸 것: 관리 포인트 제목
 */
const medShort = (name) => String(name ?? '').split(/[(/]/)[0].trim() || name;
const dailyMeds = (guide) => (guide.howTo ?? []).filter((m) => !m.asNeeded && 'dose' in m);
/** 한눈에 보기에 적을 것이 있는지 */
export const hasGlance = (guide) => dailyMeds(guide).length > 0 || guide.asNeededMeds?.length > 0 || guide.focus?.length > 0;
export function GuideAtAGlance({ guide }) {
  const daily = dailyMeds(guide);
  const asNeeded = guide.asNeededMeds ?? [];
  const focus = guide.focus ?? [];
  if (!hasGlance(guide)) return null;
  const Row = ({ label, children }) => (
    <div className="grid grid-cols-[76px_minmax(0,1fr)] gap-3 py-3 first:pt-0 last:pb-0 lg:grid-cols-[96px_minmax(0,1fr)]">
      <dt className="pt-px text-13 font-semibold text-muted">{label}</dt>
      <dd className="flex min-w-0 flex-col gap-1.5">{children}</dd>
    </div>
  );
  const Med = ({ name, parts }) => (
    <p className="flex flex-col">
      <span className="break-words text-15 font-semibold">{name}</span>
      <span className="text-14 text-muted">{parts.filter(Boolean).map(withCommas).join(', ')}</span>
    </p>
  );
  return (
    <dl className="flex flex-col divide-y divide-line">
      {daily.length > 0 && (
        <Row label="매일">
          {daily.map((m) => (
            <Med key={m.name} name={medShort(m.name)} parts={[m.dose, m.timing || (m.perDay && `하루 ${m.perDay}`), m.days]} />
          ))}
        </Row>
      )}
      {asNeeded.length > 0 && (
        <Row label="필요할 때만">
          {asNeeded.map((m) => (
            <Med key={m.name} name={m.name} parts={[m.dose, m.interval && `${m.interval} 간격`, m.maxPerDay && `하루 ${m.maxPerDay}까지`]} />
          ))}
        </Row>
      )}
      {focus.length > 0 && (
        <Row label="신경 쓸 것">
          <p className="flex flex-wrap gap-1.5">
            {focus.map((t) => (
              <span key={t} className="rounded-pill bg-brand-soft px-2.5 py-1 text-13 font-semibold text-brand">{t}</span>
            ))}
          </p>
        </Row>
      )}
    </dl>
  );
}

/** 알레르기 안내 — 서버 allergyNotice 한 줄. 약 이야기 위에 한 번만 보여요. */
export function AllergyNotice({ text }) {
  if (!text) return null;
  return (
    <p className="flex items-start gap-2.5 rounded-xl bg-mark-soft px-4 py-3 text-15 text-mark-ink">
      <Info size={20} strokeWidth={2} className="mt-0.5 shrink-0" aria-hidden />
      {text}
    </p>
  );
}

/**
 * 기본 가이드 안내 — AI 설명을 만들지 못해 처방 내용과 기본 주의만 담긴 가이드(서버 status 'fallback')일 때.
 * 다시 만들기는 같은 가이드 만들기 API를 부르면 서버가 기본 가이드일 때만 새로 만들어요(#211).
 * state: 'idle' | 'busy' | 'still' (다시 만들었지만 또 기본 가이드) | 'error'
 */
export function FallbackGuideNotice({ state = 'idle', error = '', onRetry, canRetry = true }) {
  const busy = state === 'busy';
  const message = state === 'still'
    ? '이번에도 자세한 설명을 만들지 못했어요. 잠시 뒤 다시 눌러 주세요.'
    : state === 'error' ? error || '가이드를 다시 만들지 못했어요. 잠시 뒤 다시 시도해 주세요.' : '';
  return (
    <section className="flex flex-col gap-3 rounded-xl bg-mark-soft px-4 py-4 text-mark-ink" aria-labelledby="fallback-guide-heading">
      <p className="flex items-start gap-2.5 text-15">
        <Info size={20} strokeWidth={2} className="mt-0.5 shrink-0" aria-hidden />
        <span className="flex flex-col gap-1">
          <strong id="fallback-guide-heading" className="font-semibold">자세한 설명을 아직 만들지 못했어요</strong>
          <span>
            지금은 처방 내용과 약 정보의 기본 주의만 보여 드려요.{' '}
            {/* 가이드 만들기는 주보호자만 할 수 있어요(서버도 주보호자만 받아요). 부보호자에게는 버튼 대신 안내만 보여요. */}
            {canRetry ? '다시 만들면 약별 설명이 채워져요.' : '주보호자가 가이드를 다시 만들면 약별 설명이 채워져요.'}
          </span>
        </span>
      </p>
      {message && <p role="status" className="text-14 font-semibold">{message}</p>}
      {canRetry && <button
        type="button"
        onClick={onRetry}
        disabled={busy}
        aria-busy={busy}
        className="inline-flex min-h-11 w-fit items-center rounded-lg border border-edge/60 bg-surface px-4 text-15 font-semibold text-ink hover:bg-paper disabled:cursor-not-allowed disabled:text-muted"
      >
        {busy ? '다시 만드는 중… (10~20초)' : '가이드 다시 만들기'}
      </button>}
    </section>
  );
}

export const TipList = ({ items }) => (
  <ul className="flex flex-col gap-2.5">
    {items.map((t) => (
      <li key={t} className="flex items-start gap-2.5 text-15">
        <span aria-hidden className="mt-[9px] size-[5px] shrink-0 rounded-full bg-brand" />
        {t}
      </li>
    ))}
  </ul>
);

/**
 * 이번 약과 함께 챙길 것 — 서버 medTips(약 계열·제형 팁).
 * groups(서버 medTipGroups)가 있으면 '항생제' 아래 '오구멘틴듀오시럽'처럼 어느 약 이야기인지 묶어 보여요. 문장은 서버 그대로예요.
 * 바르는 약이 하나라도 있으면 제목을 '약 쓸 때'로 해요(크림에 '먹일 때'라고 하지 않게).
 */
export function MedTips({ items, groups = [], hasTopical = false }) {
  if (!items?.length) return null;
  const title = hasTopical ? '약 쓸 때 챙길 것' : '약 먹일 때 챙길 것';
  return (
    <CardSection title={title}>
      {groups.length > 0 ? (
        <div className="flex flex-col divide-y divide-line">
          {groups.map((g) => (
            <div key={`${g.label ?? 'etc'}|${g.items[0]}`} className="flex flex-col gap-2.5 py-4 first:pt-0 last:pb-0">
              <div className="flex flex-col">
                <h3 className="text-14 font-semibold text-muted">{withCommas(g.label ?? '그 밖에 챙길 것')}</h3>
                {g.medicines?.length > 0 && <p className="text-13 text-muted">{g.medicines.join(', ')}</p>}
              </div>
              <TipList items={g.items} />
            </div>
          ))}
        </div>
      ) : <TipList items={items} />}
    </CardSection>
  );
}

/**
 * 나이별 주의 — 아이 월령에 맞는 공통 주의(서버 ageNotes, 출처 있는 템플릿 문장 그대로).
 */
export function AgeNotes({ items }) {
  if (!items?.length) return null;
  return <CardSection title="아이 나이에 맞춰 알아 둘 것"><TipList items={items} /></CardSection>;
}

/**
 * 필요할 때 쓰는 약 — 처방에 적힌 1회 양·간격·하루 최대 횟수를 큰 숫자로 보여요. 카드 안에 넣어 써요.
 * 앱이 양이나 횟수를 계산하지 않아요(처방값만). 값이 없는 칸은 '—'로 비워요.
 */
export function AsNeededMeds({ meds }) {
  if (!meds?.length) return null;
  return (
    <ul className="flex flex-col gap-5">
      {meds.map((m) => {
        const cells = [['1회 양', m.dose], ['간격', m.interval], ['하루 최대', m.maxPerDay]];
        return (
          <li key={m.name} className="flex flex-col gap-2.5">
            <p className="flex flex-wrap items-center gap-2">
              <span className="break-words text-16 font-bold">{m.name}</span>
              <span className="rounded-pill bg-mark-soft px-2.5 py-0.5 text-12 font-semibold text-terra-ink">필요할 때</span>
              <span className="ml-auto text-12 text-muted">처방전 기준</span>
            </p>
            <dl className="grid grid-cols-3 divide-x divide-line">
              {cells.map(([k, v]) => (
                <div key={k} className="flex min-w-0 flex-col gap-0.5 px-3 first:pl-0">
                  <dt className="text-12 text-muted">{k}</dt>
                  <dd className="break-words text-17 font-bold tabular-nums">{v || <><span className="text-muted" aria-hidden>—</span><span className="sr-only">처방에 없음</span></>}</dd>
                </div>
              ))}
            </dl>
          </li>
        );
      })}
    </ul>
  );
}

/**
 * 아이 상태 살펴보기 — 병명을 모르거나 자료가 없을 때(서버 lifeObserve, fe-10). 공통 관리 포인트(출처 있는 템플릿)의
 * 제목·이유·행동을 한 카드로 보여 줘요. 위험 신호와 같은 행동은 서버가 빼고 보내요. 새 문장은 없어요.
 */
export function LifeObserve({ observe }) {
  if (!observe) return null;
  return (
    <CardSection title={observe.title}>
      <div className="flex flex-col gap-2">
        {observe.why && <p className="text-15 text-ink">{observe.why}</p>}
        {observe.actions?.length > 0 && (
          <ul className="flex flex-col gap-2">
            {observe.actions.map((t) => (
              <li key={t} className="flex items-start gap-2.5 text-15">
                <Check size={18} strokeWidth={2.25} className="mt-[3px] shrink-0 text-brand" aria-hidden />
                {t}
              </li>
            ))}
          </ul>
        )}
        <p className="text-13 text-muted">처지거나 숨쉬기가 힘들어 보이면 &lsquo;이럴 땐 바로 병원에 가세요&rsquo;를 확인해 주세요.</p>
      </div>
    </CardSection>
  );
}

/**
 * 진료가 필요할 때 — 질병관리청 원문의 진료·관찰 문장(서버 lifeSafety). 원문 인용이라 글자를 고치거나 자르지 않아요.
 * 위험 신호 카드와 같은 말은 서버가 빼고 보내요. 생활 안내 8칸과 따로라 집에서 돌보는 문장을 밀어내지 않아요.
 */
export function LifeSafety({ items }) {
  if (!items?.length) return null;
  return (
    <CardSection title="진료가 필요할 때">
      <div className="flex flex-col gap-2">
        <ul className="flex flex-col gap-2">
          {items.map((t) => (
            <li key={t} className="flex items-start gap-2.5 text-15">
              <Stethoscope size={18} strokeWidth={2} className="mt-[3px] shrink-0 text-mark-ink" aria-hidden />
              {t}
            </li>
          ))}
        </ul>
        <p className="text-13 text-muted">질병관리청 안내 원문이에요. 급한 신호는 &lsquo;이럴 땐 바로 병원에 가세요&rsquo;를 확인해 주세요.</p>
      </div>
    </CardSection>
  );
}

/**
 * 생활 안내 — 서버가 나눈 칸(집에서 돌보기 등)마다 가는 줄로 나눠 보여요. 바깥 카드는 가이드 화면이 그려요. 문장은 서버 life 그대로예요.
 * 질병관리청 원문 인용 문장(공공누리 제4유형, 변경금지)이 들어 있어서 줄이거나 고치지 않아요. 출처는 GuideSources가 보여요.
 */
export function LifeSections({ sections, items }) {
  const list = sections?.length ? sections : items?.length ? [{ title: '', items }] : [];
  if (!list.length) return null;
  return (
    <CardSection title="집에서 돌볼 때">
      <div className="flex flex-col divide-y divide-line">
        {list.map((sec) => (
          <div key={sec.title || 'life'} className="flex flex-col gap-2 py-4 first:pt-0 last:pb-0">
            {sec.title && <h3 className="text-15 font-bold">{sec.title}</h3>}
            <ul className="flex flex-col gap-2">
              {sec.items.map((t) => (
                <li key={t} className="flex items-start gap-2.5 text-15">
                  <Check size={18} strokeWidth={2.25} className="mt-[3px] shrink-0 text-brand" aria-hidden />
                  {t}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </CardSection>
  );
}

/**
 * 참고한 자료 — 서버 sources 그대로(제목·주소). 질병관리청 원문은 제목에 '공공누리 제4유형, 원문 인용'이 들어 있어요.
 * 가이드 탭과 상관없이 늘 있어요(출처 표시 의무). 화면이 길어지지 않게 평소엔 접어 두고 '출처 보기'를 누르면 펼쳐져요.
 */
export function GuideSources({ sources }) {
  if (!sources?.length) return null;
  return (
    <details className="group">
      <summary className="flex min-h-11 cursor-pointer list-none items-center gap-1 text-14 font-semibold text-muted [&::-webkit-details-marker]:hidden">
        출처 보기
        <ChevronDown size={16} className="transition-transform group-open:rotate-180" aria-hidden />
      </summary>
      <ul className="mt-1 flex flex-col gap-1.5">
        {sources.map((s) => (
          <li key={s.id} className="flex items-start gap-2 text-13 text-muted">
            <span aria-hidden className="mt-[8px] size-[4px] shrink-0 rounded-full bg-edge" />
            <span className="flex min-w-0 flex-col break-words">
              {s.url ? (
                <a href={s.url} target="_blank" rel="noopener noreferrer" className="text-ink underline underline-offset-2 hover:text-brand">
                  {s.title}
                  <ExternalLink size={12} className="ml-1 inline-block align-[-1px]" aria-hidden />
                  <span className="sr-only">(새 창)</span>
                </a>
              ) : <span className="text-ink">{s.title}</span>}
            </span>
          </li>
        ))}
      </ul>
    </details>
  );
}

export function Disclaimer() {
  return (
    <p className="border-t border-line pt-4 text-13 text-muted">
      이 가이드는 처방 내용을 쉽게 풀어 쓴 참고 자료이고, 진단이나 처방을 대신하지 않아요. 양을 바꾸거나 약을 끊기 전에는 꼭 약사나 의사에게 물어봐 주세요.
    </p>
  );
}
