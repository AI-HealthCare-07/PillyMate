import { useCallback, useEffect, useRef, useState } from 'react';
import { Check, Info, Pencil, Plus, Trash2 } from 'lucide-react';
import { Button, IconButton } from '../ui/Button.jsx';
import { Field, SelectField } from '../ui/Field.jsx';
import { Highlight, LowValue } from './Highlight.jsx';
import { USAGE_MAX_LENGTH, USAGE_OPTIONS, initialUsage, usageMode } from '../../data/usageOptions.js';
import { isAsNeeded } from '../../state/records.jsx';
import {
  TOPICAL_DOSE_DEFAULT,
  acceptCountInput,
  acceptDaysInput,
  acceptDoseInput,
  cardDoseUnit,
  chooseAsNeeded,
  countInputError,
  daysInputError,
  doseInputError,
  doseUnitText,
  isTopical,
  looksVaginal,
  needsAsNeededCheck,
  needsRouteCheck,
  routeAfterRename,
  showReadMaxCount,
  withAsNeededEdit,
  withDoseUnit,
} from '../../api/prescriptionConfirm.js';
import { countDoseText } from '../../api/doseCount.js';
import { MIN_QUERY_LENGTH, searchDrugs } from '../../api/drugs.js';

/** 약 카드 칸 — 1회 양·하루·기간·용법(확인 화면과 약 카드가 같이 써요). */
export const medFields = [
  ['dose', '1회 양'],
  ['perDay', '하루'],
  ['days', '기간'],
  ['timing', '용법'],
];

/* ── 약 이름 확인 (서버가 정한 단계 med.nameCheck.level) ──
 * - notice: 보험코드로 같은 제품이 확인됐거나 상표는 그대로 표기만 바뀐 보정 — 짧은 안내만, 골라야 확정되는 건 아니에요.
 * - required: 글자 비교로만 고친 이름, 보험코드와 이름이 다른 약 — 보호자가 고르거나(이름 그대로 확인) 직접 고쳐야 확정돼요.
 * 1회 양·용법만 고치면 이름을 확인한 것이 아니에요. 두 이름은 덮어쓰지 않고, 지금 적용된 이름(med.name)과 따로 둬요.
 */
export const NAME_CHOICES = {
  original: '처음 인식한 이름',
  corrected: '자동 보정된 이름',
  custom: '직접 수정한 이름',
  confirmed: '읽은 이름 그대로',
};
// 보호자에게 보여 주는 이유 — 보험코드라는 말은 쓰지 않아요(검증은 서버 안에서만).
const REVIEW_REASONS = {
  code_confirmed: '처방 정보로 같은 약인지 확인했어요.',
  product_confirmed: '공식 약품 정보와 이름·함량이 같아요.',
  name_only: '글자 모양만 보고 고친 이름이라 확인이 필요해요.',
  code_conflict: '처방 정보와 이름이 맞지 않아 확인이 필요해요.',
};

// 접힌 안내(notice)에 쓰는 짧은 이유
const REVIEW_SHORT = { code_confirmed: '처방 정보로 같은 약 확인', product_confirmed: '공식 약품 정보로 확인' };

/**
 * 칸 확인 — OCR이 확인을 요청한 칸(low)과 보호자의 처리(resolved)를 따로 둬요.
 * resolved: 'edited'(값을 고쳐 저장) | 'checked'(값이 맞다고 확인). 둘 다 아니면 경고를 계속 보여요.
 */
export const needsFieldCheck = (v) => Boolean(v?.low && !v.resolved);

function fieldHelp(field) {
  if (!needsFieldCheck(field)) return undefined;
  const reason = field.reason ?? '확인 필요';
  if (field.mismatch) return `${reason} (숫자가 서로 달라요)`;
  if (field.question) return `${reason} (필요할 때만 쓰는 약인지에 따라 달라요)`;
  return `${reason} (흐릿하게 읽혔어요)`;
}

/** 숫자만 있고 단위가 없는 1회 양 (바르는 약 제외) — '단위 입력 필요' */
export const missingUnit = (med) => !isTopical(med) && /^\d+(\.\d+)?$/.test(String(med.dose?.value ?? '').trim());

/** 이름 확인이 남은 약인지 — 서버가 required로 정한 약만 */
export const needsNameCheck = (med) => Boolean(med.nameCheck && med.nameCheck.level !== 'notice' && !med.nameCheck.choice);

/** 지금 이름이 두 이름 중 어느 것인지 — 둘 다 아니면 직접 고친 이름 */
export function nameChoiceOf(nameCheck, name) {
  const key = String(name ?? '').trim();
  if (nameCheck.conflict) return 'custom';
  if (key === nameCheck.original) return 'original';
  if (key === nameCheck.corrected) return 'corrected';
  return 'custom';
}

/**
 * 두 이름 중 하나를 골라요. 이름이 바뀌면 이전 이름으로 고른 제품(item_seq·공식 이름·성분)을 지워요 —
 * 화면 이름만 바뀌고 가이드가 이전 약 정보를 쓰지 않게요. (보험코드는 서버가 이름을 보고 다시 판단해요)
 */
export function chooseName(med, choice) {
  if (choice === 'confirmed') return { ...med, nameCheck: { ...med.nameCheck, choice } };
  const name = med.nameCheck[choice];
  const renamed = name !== med.name;
  return {
    ...med,
    ...routeAfterRename(med, { name }),
    name,
    nameCheck: { ...med.nameCheck, choice },
    ...(renamed ? { itemSeq: null, officialName: null, ingredient: null, routeChoice: null } : {}),
  };
}

/** 연필로 고쳐 저장했을 때 — 이름이나 고른 제품이 바뀌었을 때만 이름을 확인한 것으로 봐요. */
function withNameEdit(before, after) {
  // 이름을 고치면 이름 칸의 '흐릿하게 읽힘' 표시는 더 묻지 않아요.
  if (after.name !== before.name && after.nameLow) after = { ...after, nameLow: false };
  // 다른 약이 됐으면 '먹는 약인지'도 다시 물어봐요.
  if (after.name !== before.name && after.routeChoice) after = { ...after, routeChoice: null };
  after = { ...after, ...routeAfterRename(before, after) };
  if (!before.nameCheck) return after;
  const renamed = after.name !== before.name || (after.itemSeq ?? null) !== (before.itemSeq ?? null);
  if (!renamed) return after;
  return { ...after, nameCheck: { ...before.nameCheck, choice: nameChoiceOf(before.nameCheck, after.name) } };
}

/** 새로 추가하는 약의 빈 값 */
export const emptyMed = () => ({
  id: crypto.randomUUID(),
  name: '',
  isNew: true,
  ...Object.fromEntries(medFields.map(([k]) => [k, { value: '' }])),
});

/** 바르는 약의 '바르는 양' 드롭다운 — 기본값 하나와 직접 입력 */
const TOPICAL_DOSE_OPTIONS = [TOPICAL_DOSE_DEFAULT];
const TOPICAL_DOSE_MAX_LENGTH = 50;

/** 칸 이름 — 바르는 약은 1회 양 대신 '바르는 양'이라고 불러요. */
const fieldLabel = (med, k, label) => (k === 'dose' && isTopical(med) ? '바르는 양' : label);

/**
 * 처음 불러올 때와 보호자가 저장할 때 1회 양을 다듬어요.
 * - 먹는 약: 숫자뿐이면('5') OCR 단위나 약 이름·제형으로 짐작한 단위를 붙여요('5mL').
 * - 흡입기·코 스프레이: 단위를 짐작할 수 없으면 횟수로 보여요('2' → '2번 흡입').
 * - 바르는 약: 비어 있으면 '적당량(얇게)'으로 채워요. 숫자 양은 안내하지 않아요.
 */
export function fillGuessedFields(med) {
  const doseText = med.dose?.value ?? '';
  if (isTopical(med)) {
    return doseText.trim() ? med : { ...med, dose: { ...med.dose, value: TOPICAL_DOSE_DEFAULT, mode: 'select' } };
  }
  const unit = cardDoseUnit(med);
  // 단위를 짐작할 수 없는 흡입기·코 스프레이는 횟수로 보여요('2' → '2번 흡입')
  const dose = unit ? withDoseUnit(doseText, unit) : countDoseText(med.name, doseText, med.timing?.value);
  return dose === doseText ? med : { ...med, dose: { ...med.dose, value: dose } };
}

/**
 * OCR로 읽은 약 카드를 확인 화면에 처음 올릴 때 — 1회 양 단위를 채우고, 용법은 문서 종류에 맞는 입력 방식으로 둬요.
 * 처방전은 읽은 용법 글 그대로(직접 입력), 약봉투는 드롭다운 값(식전 30분·식후 30분·필요시)이 기본이에요.
 * 바르는 약은 OCR이 읽은 숫자 양('1', '1g')이나 '적당량'을 '적당량(얇게)'으로 바꾸고, 그 밖의 글은 직접 입력으로 남겨요.
 */
export function prepareOcrMed(med, sourceType) {
  const usage = initialUsage(med.timing?.value, { sourceType, asNeeded: isAsNeeded(med) });
  const timing = { ...med.timing, value: usage.value, mode: usage.mode };
  if (isTopical(med)) {
    const text = String(med.dose?.value ?? '').trim();
    const dose = !text || /^\d|적당/.test(text) ? { value: TOPICAL_DOSE_DEFAULT, mode: 'select' } : { value: text, mode: 'custom' };
    return showReadMaxCount({ ...med, dose: { ...med.dose, ...dose }, timing });
  }
  return showReadMaxCount({ ...fillGuessedFields(med), timing });
}

/** 비어 있는 칸인지 — 필요할 때 먹는 약은 정해진 기간이 없어서 비어 있어도 돼요. 비어 있어도 가이드는 만들 수 있어요. */
export const isMissing = (med, k) => !String(med[k]?.value ?? '').trim() && !(k === 'days' && isAsNeeded(med));

function Value({ v, missing, noUnit }) {
  // 읽지 못한 칸은 노란 형광펜으로 표시해요. 채우지 않아도 가이드는 만들 수 있어요.
  if (missing) return <Highlight className="text-14">비어 있음</Highlight>;
  if (!v.value) return <span className="text-14 font-medium text-faint">정해진 기간 없음</span>;
  if (needsFieldCheck(v)) return <LowValue value={v.value} stacked size="text-16" label={v.reason} />;
  if (noUnit) return <LowValue value={v.value} stacked size="text-16" label="단위 입력 필요" />;
  return <span className="text-16 font-medium">{v.value}</span>;
}

/**
 * 약 이름 줄바꿈 자리 — 한글 바로 뒤 함량 숫자 앞, '/'·')' 뒤에 줄바꿈 자리를 넣어요.
 * 띄어쓰기 없는 약 이름이 '125m / g'처럼 함량 중간에서 끊기지 않고 '…건조시럽 / 125mg'로 나뉘어요.
 */
export function BreakableName({ text }) {
  const parts = String(text ?? '').split(/(?<=[가-힣])(?=\d)|(?<=[/)])/);
  return parts.map((part, i) => (
    // eslint-disable-next-line react/no-array-index-key
    <span key={i}>{i > 0 && <wbr />}{part}</span>
  ));
}

/** 두 이름에서 바뀐 부분만 — 앞뒤로 같은 글자를 떼요. '토브렉스0.3%점인액'·'토브렉스0.3%점안액' → 앞 '토브렉스0.3%점', 바뀐 '인'/'안', 뒤 '액' */
export function changedPart(a, b) {
  let head = 0;
  while (head < a.length && head < b.length && a[head] === b[head]) head += 1;
  let tail = 0;
  while (tail < a.length - head && tail < b.length - head && a[a.length - 1 - tail] === b[b.length - 1 - tail]) tail += 1;
  return { head, tail };
}

/** 이름 하나를 그리되 바뀐 글자만 형광펜으로 강조해요. 화면 낭독기에는 이름 전체만 읽혀요. */
function MarkedName({ name, head, tail }) {
  const mid = name.slice(head, name.length - tail);
  return (
    <span className="break-words text-15 font-semibold text-ink">
      <BreakableName text={name.slice(0, head)} />
      {mid ? <mark className="rounded-[3px] bg-mark px-0.5 text-mark-ink">{mid}</mark> : <span aria-hidden className="mx-px inline-block h-[1em] w-0.5 translate-y-0.5 bg-mark-ink" />}
      <BreakableName text={name.slice(name.length - tail)} />
    </span>
  );
}

/**
 * 자동 보정된 약 이름 확인 — 약 이름 아래 노란 영역. 두 이름을 카드로 고르고, 고르면 한 줄로 접혀요.
 * 두 이름에서 바뀐 글자만 강조하고, 위에 '바뀐 부분'을 짧게 보여 줘서 긴 이름을 다시 다 읽지 않아도 돼요.
 * docWithAnd: '처방전과' / '약봉투와'
 */
function NameCheck({ med, docWithAnd, docName, onChoose, onEdit }) {
  const { nameCheck } = med;
  const notice = nameCheck.level === 'notice';
  const [expanded, setExpanded] = useState(false);
  const choose = (choice) => {
    onChoose(choice);
    setExpanded(false);
  };

  // 안내 단계(notice)는 고르지 않아도 돼요 — 한 줄 안내와 '변경 보기'만 보여요.
  if (notice && !nameCheck.choice && !expanded) {
    return (
      <div className="flex min-h-12 items-center gap-2.5 rounded-lg border border-line bg-paper py-1 pl-3.5 pr-1">
        <Info size={18} strokeWidth={2} className="shrink-0 text-muted" aria-hidden />
        <p className="min-w-0 flex-1 text-14">
          <span className="block font-semibold">약 이름 자동 보정</span>
          <span className="block text-13 text-muted">{REVIEW_SHORT[nameCheck.reason] ?? ''}</span>
        </p>
        <button
          type="button"
          onClick={() => setExpanded(true)}
          aria-label={`${med.name} 바뀐 이름 보기`}
          className="inline-flex min-h-11 shrink-0 items-center rounded-md px-2.5 text-13 font-medium text-muted underline hover:bg-sunk hover:text-ink"
        >
          변경 보기
        </button>
      </div>
    );
  }

  if (nameCheck.choice && !expanded) {
    return (
      <div className="flex min-h-12 items-center gap-2.5 rounded-lg bg-brand-soft py-1 pl-3.5 pr-1">
        <span aria-hidden className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-brand text-on-brand">
          <Check size={13} strokeWidth={3} />
        </span>
        <p className="min-w-0 flex-1 text-14">
          <span className="block font-semibold">약 이름을 확인했어요</span>
          <span className="block text-13 text-muted">{NAME_CHOICES[nameCheck.choice]}</span>
        </p>
        <button
          type="button"
          onClick={() => setExpanded(true)}
          aria-label={`${med.name} 약 이름 다시 선택`}
          className="inline-flex min-h-11 shrink-0 items-center rounded-md px-2.5 text-13 font-medium text-muted underline hover:bg-paper hover:text-ink"
        >
          다시 선택
        </button>
      </div>
    );
  }

  const fold = (nameCheck.choice || notice) && (
    <button type="button" onClick={() => setExpanded(false)} className="-my-2 inline-flex min-h-11 shrink-0 items-center rounded-md px-2 text-13 font-medium text-muted hover:bg-paper hover:text-ink">
      접기
    </button>
  );

  // 이름을 확실하게 확인하기 어려운 약(내부적으로 보험코드와 이름이 다른 제품) — 보험코드 이야기는 하지 않아요.
  // 사진에서 인식한 이름을 보여 주고 '이름이 맞아요' 또는 '이름 수정'(기존 연필 수정 화면). 확인해도 서버는 충돌한 코드를 쓰지 않아요.
  if (nameCheck.conflict) {
    return (
      <div className="flex flex-col gap-3 rounded-lg border border-mark bg-mark-soft p-3.5">
        <div className="flex flex-col gap-1 text-14 text-mark-ink">
          <p className="font-semibold">약 이름을 정확하게 확인하기 어려워요.</p>
          <p>{docName}에 적힌 약 이름이 아래 이름과 같은지 확인해 주세요.</p>
        </div>
        <div className="rounded-md border border-edge/50 bg-surface px-3 py-2.5">
          <span className="block text-13 text-muted">사진에서 인식한 이름</span>
          <span className="block break-words text-15 font-semibold text-ink"><BreakableName text={nameCheck.readName ?? med.name} /></span>
        </div>
        <div className="flex gap-2">
          <Button className="h-11 flex-1 px-3 text-15" onClick={() => choose('confirmed')} aria-pressed={nameCheck.choice === 'confirmed'}>
            이름이 맞아요
          </Button>
          <Button variant="secondary" className="h-11 flex-1 px-3 text-15" onClick={onEdit}>
            이름 수정
          </Button>
        </div>
        {fold && <div className="flex justify-end">{fold}</div>}
      </div>
    );
  }

  const { head, tail } = changedPart(nameCheck.original, nameCheck.corrected);
  // 바뀐 부분 앞뒤로 두 글자씩만 보여 줘요 ('점인액 → 점안액')
  const around = (name) => name.slice(Math.max(0, head - 2), Math.min(name.length, name.length - tail + 2));
  return (
    <div className="flex flex-col gap-3 rounded-lg border border-mark bg-mark-soft p-3.5">
      <div className="flex flex-col gap-1 text-14 text-mark-ink">
        <p className="font-semibold">약 이름이 자동으로 보정되었어요.</p>
        {nameCheck.reason && <p className="text-13">{REVIEW_REASONS[nameCheck.reason]}</p>}
        <p>{notice ? `필요하면 ${docWithAnd} 비교해 다른 이름을 고를 수 있어요.` : `${docWithAnd} 비교해 올바른 약 이름을 선택해 주세요.`}</p>
        <p className="break-words text-13">
          바뀐 부분: <span className="font-semibold">{around(nameCheck.original)}</span> → <span className="font-semibold">{around(nameCheck.corrected)}</span>
        </p>
      </div>
      <div role="radiogroup" aria-label={`${med.name} 약 이름 고르기`} className="flex flex-col gap-2">
        {['original', 'corrected'].map((key) => {
          const on = nameCheck.choice === key;
          return (
            <button
              key={key}
              type="button"
              role="radio"
              aria-checked={on}
              aria-label={`${NAME_CHOICES[key]} ${nameCheck[key]}`}
              onClick={() => choose(key)}
              className={`flex w-full min-w-0 items-start gap-2.5 rounded-md border px-3 py-2.5 text-left transition-colors ${
                on ? 'border-brand bg-brand-soft ring-1 ring-inset ring-brand' : 'border-edge/50 bg-surface hover:border-edge/70'
              }`}
            >
              <span
                aria-hidden
                className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border ${
                  on ? 'border-brand bg-brand text-on-brand' : 'border-edge bg-surface'
                }`}
              >
                {on && <Check size={13} strokeWidth={3} />}
              </span>
              <span aria-hidden className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="text-13 text-muted">{NAME_CHOICES[key]}</span>
                <MarkedName name={nameCheck[key]} head={head} tail={tail} />
              </span>
            </button>
          );
        })}
      </div>
      {nameCheck.choice === 'custom' && (
        <p className="break-words text-13 text-ink">
          지금 적용된 이름({NAME_CHOICES.custom}): <span className="font-semibold">{med.name}</span>
        </p>
      )}
      <div className="flex items-center justify-between gap-3">
        <p className="min-w-0 text-13 text-mark-ink">
          두 이름 모두 다르다면{' '}
          <button type="button" onClick={onEdit} className="font-semibold underline">직접 수정</button>
          해 주세요.
        </p>
        {fold}
      </div>
    </div>
  );
}

/**
 * 먹는 약인지 확인 — 이름·제형·단위로 알 수 없는 약만 물어봐요(needsRouteCheck). 고르기 전에는 등록할 수 없어요.
 * 앱이 짐작해 먹는 약으로 정하면 주사약에도 '먹일 시간'이라고 알려서, 모르면 약국·병원에 물어보게 해요.
 */
const ROUTE_CHOICES = [['ORAL', '먹는 약이에요'], ['EXTERNAL', '먹는 약이 아니에요']];

function RouteCheck({ med, onChoose }) {
  const pending = needsRouteCheck(med);
  if (!pending && !med.routeChoice) return null;
  return (
    <div className={`flex flex-col gap-3 rounded-lg border p-3.5 ${pending ? 'border-mark bg-mark-soft' : 'border-line bg-paper'}`}>
      <div className={`flex flex-col gap-1 text-14 ${pending ? 'text-mark-ink' : 'text-ink'}`}>
        <p className="font-semibold">먹는 약이 맞나요?</p>
        {pending && <p>{looksVaginal(med.name) ? '질에 넣는 약(질정)일 수도 있어서' : '주사약일 수도 있어서'} 확인이 필요해요. 모르면 약국이나 처방한 병원에 물어본 뒤 골라 주세요.</p>}
      </div>
      <div role="radiogroup" aria-label={`${med.name} 먹는 약인지 고르기`} className="flex gap-2">
        {ROUTE_CHOICES.map(([value, label]) => {
          const on = med.routeChoice === value;
          return (
            <button
              key={value}
              type="button"
              role="radio"
              aria-checked={on}
              onClick={() => onChoose(value)}
              className={`min-h-11 flex-1 rounded-md border px-3 text-15 font-medium transition-colors ${
                on ? 'border-brand bg-brand-soft ring-1 ring-inset ring-brand' : 'border-edge/50 bg-surface hover:border-edge/70'
              }`}
            >
              {label}
            </button>
          );
        })}
      </div>
    </div>
  );
}

const AS_NEEDED_CHOICES = [['PRN', '필요할 때만 써요'], ['REGULAR', '정해진 대로 써요']];

function AsNeededCheck({ med, onChoose }) {
  const pending = needsAsNeededCheck(med);
  // 필요시로 바꾼 뒤에도 다시 고를 수 있게 질문을 남겨요.
  if (!med.asNeededCheck || (!pending && !med.asNeededChoice)) return null;
  return (
    <div className={`flex flex-col gap-3 rounded-lg border p-3.5 ${pending ? 'border-mark bg-mark-soft' : 'border-line bg-paper'}`}>
      <p className={`text-14 font-semibold ${pending ? 'text-mark-ink' : 'text-ink'}`}>필요할 때만 쓰는 약인가요?</p>
      <div role="radiogroup" aria-label={`${med.name} 필요할 때만 쓰는 약인지 고르기`} className="flex gap-2">
        {AS_NEEDED_CHOICES.map(([value, label]) => {
          const on = med.asNeededChoice === value;
          return (
            <button
              key={value}
              type="button"
              role="radio"
              aria-checked={on}
              onClick={() => onChoose(value)}
              className={`min-h-11 flex-1 rounded-md border px-3 text-15 font-medium transition-colors ${
                on ? 'border-brand bg-brand-soft ring-1 ring-inset ring-brand' : 'border-edge/50 bg-surface hover:border-edge/70'
              }`}
            >
              {label}
            </button>
          );
        })}
      </div>
    </div>
  );
}

/** 보기 상태 — 약 이름 17 SemiBold + 값 칸(모바일 2×2, 데스크톱 4칸). 연필 버튼은 누르는 칸(44px)을 오른쪽 여백까지 써서 아이콘을 내용 오른쪽 끝에 맞춰요 */
function MedView({ med, onEdit, editRef, docWithAnd, docName, onChooseName, onChooseRoute, onChooseAsNeeded }) {
  return (
    <>
      <div className="flex items-start gap-1">
        <h4 className="min-w-0 flex-1 break-words pt-2.5 text-17 font-semibold"><BreakableName text={med.name} /></h4>
        <IconButton ref={editRef} icon={Pencil} label={`${med.name} 고치기`} tone="muted" onClick={onEdit} className="-mr-2.5 shrink-0" />
      </div>
      {med.nameLow && <p className="-mt-2 text-12 font-semibold text-mark-ink">이름 확인 · 글자가 흐릿하게 읽혔어요</p>}
      {med.nameCheck && <NameCheck med={med} docWithAnd={docWithAnd} docName={docName} onChoose={onChooseName} onEdit={onEdit} />}
      <RouteCheck med={med} onChoose={onChooseRoute} />
      <AsNeededCheck med={med} onChoose={onChooseAsNeeded} />
      <dl className="grid grid-cols-2 gap-x-4 gap-y-3.5 sm:grid-cols-4">
        {medFields.map(([k, label]) => (
          <div key={k} className="flex min-w-0 flex-col gap-0.5">
            <dt className="text-13 text-muted">{fieldLabel(med, k, label)}</dt>
            <dd><Value v={med[k]} missing={isMissing(med, k)} noUnit={k === 'dose' && missingUnit(med)} /></dd>
          </div>
        ))}
      </dl>
    </>
  );
}

const CUSTOM = '직접 입력'; // 드롭다운 맨 아래 항목 — 고르면 글 입력칸이 나와요
const INPUT_BOX = 'h-13 w-full rounded-md border border-edge/50 bg-surface px-4 text-16 text-ink placeholder:text-faint hover:border-edge/70 focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand-soft';

/**
 * 드롭다운 + 직접 입력 — 용법(식전 30분·식후 30분·필요시)과 바르는 양(적당량(얇게))에 써요.
 * '직접 입력'을 고르면 아래에 글 입력칸이 나와요. 드롭다운 값에서 바꾸면 그 글을 입력칸에 넣어 둬서 조금만 고칠 수 있어요.
 */
function ChoiceField({ label, name, value, mode, options, onChange, helper, maxLength, placeholder }) {
  const inputRef = useRef(null);
  const switchedToCustom = useRef(false);
  useEffect(() => {
    if (mode === 'custom' && switchedToCustom.current) inputRef.current?.focus();
    switchedToCustom.current = false;
  }, [mode]);
  const pick = (e) => {
    const picked = e.target.value;
    if (picked === CUSTOM) {
      switchedToCustom.current = true;
      onChange({ value, mode: 'custom' });
    } else {
      onChange({ value: picked, mode: 'select' });
    }
  };
  return (
    <div className={`flex flex-col gap-2 ${mode === 'custom' ? 'col-span-2' : ''}`}>
      <SelectField
        label={label}
        name={name}
        value={mode === 'custom' ? CUSTOM : value}
        onChange={pick}
        options={[...options, CUSTOM]}
        helper={mode === 'custom' ? undefined : helper}
      />
      {mode === 'custom' && (
        <>
          <input
            ref={inputRef}
            aria-label={`${label} 직접 입력`}
            value={value}
            onChange={(e) => onChange({ value: e.target.value, mode: 'custom' })}
            maxLength={maxLength}
            placeholder={placeholder}
            className={INPUT_BOX}
          />
          {helper && <p className="text-13 text-muted">{helper}</p>}
        </>
      )}
    </div>
  );
}

// 약학정보원 — 새 창 바로가기만 걸어요.
// - 통합 검색: 적은 이름을 검색어로 넣어 열어요(health.kr 검색 버튼이 여는 주소와 같은 형식).
// - 낱알 식별: 주소로 조건을 미리 넣을 수 없어 첫 화면만 열어요.
// 이용약관(health.kr/notice/terms)에 따라 화면을 앱 안에 넣거나(iframe) 결과를 가져와 저장·가공하지 않아요
// (제12조 ⑦ 2호·제17조 2호·제32조 ② 14호: 사전 승낙 없는 복제·제3자 제공·상업적 이용 금지).
// 제20조 ①(정보로 의사의 처방을 무시하면 안 됨)에 맞춰 결과는 참고만 하라고 적어요.
// 이 문구는 약 카드마다 되풀이하지 않고, 바로가기가 보이는 카드가 있을 때 약 목록 위에 한 번만 보여 줘요(MedList).
// 목록이 길면 그 문구가 화면 밖으로 밀리므로 바로가기 글자에도 '(참고용)'을 붙여요.
const KPIC_IDENTIFY_URL = 'https://www.health.kr/searchIdentify';
const kpicSearchUrl = (name) =>
  `https://www.health.kr/searchResult?search_word=${encodeURIComponent(name)}&search_flag=all`;
const KPIC_LINK_CLASS = 'font-medium text-ink underline underline-offset-2 hover:text-brand';
const KPIC_NOTICE = '약학정보원에서 찾은 내용은 참고만 하고, 처방과 다르면 약국에 물어봐 주세요.';

const SEARCH_DELAY_MS = 300; // 글자를 칠 때마다가 아니라, 손을 멈춘 뒤 한 번만 검색해요

/**
 * 약 이름 칸 + 제품 고르기 (S-04).
 * 적은 이름으로 허가 품목을 찾아 보여 주고, 보호자가 고르면 그 제품(item_seq)으로 정해요.
 * 고르지 않아도 저장할 수 있어요 — 그때는 이름만 저장되고 가이드는 이름으로 약 정보를 찾아요.
 */
function DrugNameField({ cardId, value, picked, onType, onPick, onUnpick, onKpicLink, error }) {
  const [found, setFound] = useState({ query: '', items: [] }); // 어떤 검색어로 찾은 결과인지 함께 기억해요
  const query = value.trim();

  useEffect(() => {
    if (picked || query.length < MIN_QUERY_LENGTH) return undefined;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      searchDrugs(query, { signal: controller.signal })
        .then((items) => setFound({ query, items }))
        .catch(() => {}); // 더 새로운 검색이 시작돼 취소된 것 — 무시해요
    }, SEARCH_DELAY_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, picked]);

  // 지금 칸에 적힌 글자로 찾은 결과만 보여 줘요 (예전 검색어의 결과가 남아 보이지 않게)
  const searched = !picked && query.length >= MIN_QUERY_LENGTH && found.query === query;
  const candidates = searched ? found.items : [];
  // 약학정보원 바로가기는 필요할 때만: 이름 칸이 비었으면 낱알 식별, 목록에서 찾지 못했으면 이름으로 찾아보기.
  const showIdentify = !picked && !query;
  const showSearch = searched && candidates.length === 0;
  const kpicShown = showIdentify || showSearch;
  useEffect(() => {
    onKpicLink?.(cardId, kpicShown);
    return () => onKpicLink?.(cardId, false);
  }, [cardId, kpicShown, onKpicLink]);

  return (
    <div className="flex flex-col gap-2">
      <Field
        label="약 이름"
        value={value}
        onChange={(e) => onType(e.target.value)}
        error={error}
        placeholder="예: 아목시실린 건조시럽"
        autoComplete="off"
        helper={picked ? undefined : '아래 목록에서 맞는 약을 고르면 가이드가 더 정확해져요'}
      />
      {picked ? (
        <div className="flex items-start justify-between gap-3 rounded-md bg-brand-soft px-3.5 py-3">
          <p className="text-14">
            <span className="font-semibold">✓ {picked.officialName}</span>
            <span className="block text-13 text-muted">성분: {picked.ingredient}</span>
          </p>
          <button type="button" onClick={onUnpick} className="shrink-0 text-13 font-medium text-muted underline">
            다시 고르기
          </button>
        </div>
      ) : candidates.length > 0 ? (
        <ul aria-label="약 후보" className="flex max-h-60 flex-col divide-y divide-line overflow-y-auto rounded-md border border-line">
          {candidates.map((d) => (
            <li key={d.item_seq}>
              <button
                type="button"
                onClick={() => onPick(d)}
                className="flex min-h-11 w-full flex-col justify-center gap-0.5 px-3.5 py-2 text-left hover:bg-sunk"
              >
                <span className="min-w-0 break-words text-15">{d.name}</span>
                <span className="line-clamp-2 break-words text-13 text-muted">{d.ingredient}</span>
              </button>
            </li>
          ))}
        </ul>
      ) : searched ? (
        <p className="text-13 text-muted">목록에서 찾지 못했어요. 적은 이름 그대로 저장돼요.</p>
      ) : null}
      {showSearch && (
        <p className="text-13 text-muted">
          <a href={kpicSearchUrl(query)} target="_blank" rel="noopener noreferrer" className={KPIC_LINK_CLASS}>
            약학정보원에서 ‘{query}’ 찾아보기 (참고용)<span className="sr-only"> (새 창)</span>
          </a>
        </p>
      )}
      {showIdentify && (
        <p className="text-13 text-muted">
          약 이름을 모르겠으면 알약의 모양·색·새겨진 글자로{' '}
          <a href={KPIC_IDENTIFY_URL} target="_blank" rel="noopener noreferrer" className={KPIC_LINK_CLASS}>
            약학정보원 낱알 식별 (참고용)<span className="sr-only"> (새 창)</span>
          </a>
          에서 찾아볼 수 있어요.
        </p>
      )}
    </div>
  );
}

/**
 * 저장할 때 칸 하나의 확인 상태. old: 지금 칸(low·reason은 최초 OCR 그대로), next: 입력한 값, checked: '값이 맞아요'
 * - 흐릿하지 않은 칸: 값만 바꿔요.
 * - 값을 고쳤고 비어 있지 않음 → 'edited'(경고 풀림). 값을 지웠으면 '비어 있음' 경고가 대신 보여요.
 * - 값 그대로 + '값이 맞아요' → 'checked'(경고 풀림). 값 그대로 + 이미 고쳐 둔 칸 → 'edited' 유지.
 * - 그 밖(값 그대로, 확인 안 함) → 경고 유지.
 */
function resolveField(old, next, checked) {
  if (!old.low) return { ...next, ...(old.mode && !next.mode ? { mode: old.mode } : {}) };
  const base = { ...next, low: true, reason: old.reason, mismatch: old.mismatch, question: old.question };
  const changed = next.value !== String(old.value ?? '').trim();
  if (changed && next.value) return { ...base, resolved: 'edited' };
  if (!changed && checked) return { ...base, resolved: 'checked' };
  if (!changed && old.resolved === 'edited') return { ...base, resolved: 'edited' };
  return base;
}

/**
 * 흐릿하게 읽힌 칸 아래의 '값이 맞아요' — 고치지 않아도 되는 값을 그 칸만 확인해요.
 * 값을 고치면 저장할 때 그 칸 경고가 풀리므로 체크는 보이지 않아요.
 */
function ValueConfirm({ checked, onChange, label }) {
  return (
    <label className="-mt-1 flex min-h-9 cursor-pointer items-center gap-2 text-13 font-medium text-mark-ink">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="h-4 w-4 shrink-0 accent-brand" aria-label={`${label} 값이 맞아요`} />
      값이 맞아요
    </label>
  );
}

/**
 * 고치기 상태 — 같은 카드 안에서 입력칸으로 바뀌어요.
 * 흐릿하게 읽힌 칸의 경고는 그 칸을 고쳐 저장했거나 '값이 맞아요'로 확인했을 때만 풀려요.
 * 아무것도 바꾸지 않고 저장하거나 취소하면 경고는 그대로예요. 최초 OCR 신뢰도(low)는 바꾸지 않아요.
 */
function MedEdit({ med, onSave, onCancel, onDelete, onKpicLink }) {
  const [draft, setDraft] = useState(() => ({
    name: med.name,
    ...Object.fromEntries(medFields.map(([k]) => [k, med[k].value])),
  }));
  // S-04에서 고른 제품 — 이미 골라 둔 약을 다시 고칠 때는 그 값으로 시작해요
  const [picked, setPicked] = useState(() =>
    med.itemSeq ? { itemSeq: med.itemSeq, officialName: med.officialName ?? med.name, ingredient: med.ingredient ?? '' } : null,
  );
  const [usage, setUsage] = useState(() => ({ value: med.timing.value, mode: usageMode(med.timing) }));
  // 바르는 양 — 지금은 먹는 약이어도 이름을 '○○연고'로 고치면 바로 쓸 수 있게 기본값을 들고 있어요.
  const [amount, setAmount] = useState(() =>
    isTopical(med) && med.dose.value
      ? { value: med.dose.value, mode: med.dose.mode ?? (med.dose.value === TOPICAL_DOSE_DEFAULT ? 'select' : 'custom') }
      : { value: TOPICAL_DOSE_DEFAULT, mode: 'select' },
  );
  const [error, setError] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});
  // '값이 맞아요'로 확인한 칸 — 이미 확인했던 칸은 체크된 채로 시작해요
  const [confirmed, setConfirmed] = useState(() =>
    Object.fromEntries(medFields.map(([k]) => [k, med[k].resolved === 'checked'])),
  );
  const formRef = useRef(null);
  // 고치는 중인 약 이름으로 단위와 바르는 약인지를 다시 짐작해요(새로 추가하는 약은 이름을 적어야 알 수 있어요).
  const editing = { ...med, name: draft.name };
  const guessedUnit = cardDoseUnit(editing);
  const topical = isTopical(editing);

  useEffect(() => {
    formRef.current?.querySelector('input')?.focus();
  }, []);

  const typeName = (value) => {
    setDraft((d) => ({ ...d, name: value }));
    setPicked(null); // 이름을 고치면 고른 제품과 달라질 수 있어서, 다시 고르게 해요
    setError('');
  };
  const pickDrug = (d) => {
    setDraft((s) => ({ ...s, name: d.name })); // 칸에는 짧은 이름을 넣어요
    setPicked({ itemSeq: d.item_seq, officialName: d.official_name, ingredient: d.ingredient });
    setError('');
  };
  // 지금 편집 중인 값으로 필요시 약인지 다시 봐요(용법을 '필요시'로 바꾸면 하루 칸에 '필요할 때, 최대 N번'을 쓸 수 있어요).
  const asNeeded = isAsNeeded({ perDay: { value: draft.perDay }, days: { value: draft.days }, timing: { value: usage.value } });
  // 입력 단계에서 막는 글자 — 확정 API 범위를 넘는 값, 음수 기호, 허용하지 않는 글자(붙여넣기도 같아요).
  // 지우는 입력(글자가 줄어듦)은 언제나 받아요: OCR이 잘못 읽은 값을 고칠 수 있게요. 잘못된 OCR 값을 임의로 바꾸지는 않아요.
  const accepts = (k, next, inputType) => {
    if (String(inputType ?? '').startsWith('delete')) return true;
    if (k === 'dose') return acceptDoseInput(next);
    if (k === 'perDay') return acceptCountInput(next, asNeeded);
    if (k === 'days') return acceptDaysInput(next);
    return true;
  };
  const set = (k) => (e) => {
    const value = e.target.value;
    if (!accepts(k, value, e.nativeEvent?.inputType)) return;
    setDraft((d) => ({ ...d, [k]: value }));
    setFieldErrors((errs) => ({ ...errs, [k]: '' }));
    if (k === 'name') setError('');
  };
  // 저장할 때 — 고친 칸만 확정 API 범위로 다시 확인해요. 손대지 않은 OCR 값은 그대로 두고(경고도 그대로) 막지 않아요.
  const inputErrorOf = (k, value) => {
    if (value === String(med[k].value ?? '').trim()) return '';
    if (k === 'dose' && !topical) return doseInputError(value, med.unit ?? null);
    if (k === 'perDay') return countInputError(value, asNeeded);
    if (k === 'days') return daysInputError(value);
    return '';
  };
  // 값이 맞아요로 확인할 수 있는 값인지 — 확정 API 범위 밖인 OCR 값은 '맞아요'로 넘기지 않고 고치게 해요.
  const confirmable = (k, value) => {
    if (k === 'dose' && !topical) return !doseInputError(value, med.unit ?? null);
    if (k === 'perDay') return !countInputError(value, asNeeded);
    if (k === 'days') return !daysInputError(value);
    return true;
  };
  const submit = (e) => {
    e.preventDefault();
    const name = draft.name.trim();
    if (!name) {
      setError('약 이름을 적어 주세요.');
      formRef.current?.querySelector('input')?.focus();
      return;
    }
    // 숫자만 적은 하루 횟수·기간은 화면 표기에 맞춰 '번'·'일'을 붙여요(값은 그대로). 손대지 않은 OCR 값은 바꾸지 않아요.
    const withSuffix = (k, value) => {
      if (value === String(med[k].value ?? '').trim() || !/^\d+$/.test(value)) return value;
      if (k === 'days') return `${value}일`;
      if (k === 'perDay' && !asNeeded) return `${value}번`;
      return value;
    };
    const typed = {
      ...Object.fromEntries(medFields.map(([k]) => [k, { value: withSuffix(k, draft[k].trim()) }])),
      timing: { value: usage.value.trim(), mode: usage.mode },
      ...(topical ? { dose: { value: amount.value.trim(), mode: amount.mode } } : {}),
    };
    const errors = Object.fromEntries(medFields.map(([k]) => [k, inputErrorOf(k, typed[k].value)]).filter(([, msg]) => msg));
    if (Object.keys(errors).length) {
      // 범위 밖 값은 저장하지 않아요(경고도 풀지 않아요). 고칠 칸으로 옮겨 줘요.
      setFieldErrors(errors);
      formRef.current?.querySelector(`[name="${Object.keys(errors)[0]}"]`)?.focus();
      return;
    }
    // 자동 입력한 단위는 보호자가 단위를 바꿨거나 1회 양 전체를 '값이 맞아요'로 확인했을 때만 풀어요.
    // 숫자만 고치거나 숫자만 적으면(단위는 다시 자동으로 붙어요) 그대로예요.
    const typedUnit = doseUnitText(typed.dose.value);
    const unitChanged = Boolean(typedUnit) && typedUnit !== doseUnitText(med.dose.value);
    onSave({
      ...med,
      name,
      isNew: false,
      ...Object.fromEntries(medFields.map(([k]) => [k, resolveField(med[k], typed[k], confirmed[k])])),
      // 1회 양(단위)을 고쳤으면 자동 입력한 단위가 아니에요
      unitGuessed: Boolean(med.unitGuessed && !unitChanged && !confirmed.dose),
      itemSeq: picked?.itemSeq ?? null,
      officialName: picked?.officialName ?? null,
      ingredient: picked?.ingredient ?? null,
    });
  };

  // 칸 하나 — 용법·바르는 양은 드롭다운+직접 입력, 나머지는 입력칸
  const renderField = (k, label) => (k === 'timing' ? (
          <ChoiceField
            label={label}
            name={k}
            value={usage.value}
            mode={usage.mode}
            options={USAGE_OPTIONS}
            onChange={setUsage}
            maxLength={USAGE_MAX_LENGTH}
            placeholder="예: 1일 3회 식후 즉시, 자기 전"
            helper={fieldHelp(med[k])}
          />
        ) : k === 'dose' && topical ? (
          <ChoiceField
            label="바르는 양"
            name={k}
            value={amount.value}
            mode={amount.mode}
            options={TOPICAL_DOSE_OPTIONS}
            onChange={setAmount}
            maxLength={TOPICAL_DOSE_MAX_LENGTH}
            placeholder="예: 손가락 한 마디만큼"
            helper={med[k].mismatch && needsFieldCheck(med[k]) ? fieldHelp(med[k]) : '바르는 약은 양을 숫자로 적지 않아도 돼요'}
          />
        ) : (
          <Field
            label={label}
            name={k}
            value={draft[k]}
            onChange={set(k)}
            error={fieldErrors[k]}
            placeholder={k === 'dose' ? '예: 5mL' : k === 'perDay' ? (asNeeded ? '예: 필요할 때, 최대 4번' : '예: 3번') : k === 'days' ? '예: 5일' : undefined}
            helper={fieldHelp(med[k]) ?? (k === 'dose' && guessedUnit ? `숫자만 적어도 돼요 (단위 ${guessedUnit})` : undefined)}
          />
        ));

  return (
    <form ref={formRef} onSubmit={submit} className="flex flex-col gap-4 py-1" aria-label={med.isNew ? '새 약 추가' : `${med.name} 고치기`}>
      <DrugNameField
        cardId={med.id}
        onKpicLink={onKpicLink}
        value={draft.name}
        picked={picked}
        onType={typeName}
        onPick={pickDrug}
        onUnpick={() => setPicked(null)}
        error={error}
      />

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {medFields.map(([k, label]) => {
          const current = k === 'timing' ? usage.value : k === 'dose' && topical ? amount.value : draft[k];
          const unchanged = String(current ?? '').trim() === String(med[k].value ?? '').trim();
          const showConfirm = med[k].low && med[k].resolved !== 'edited' && unchanged && Boolean(String(current ?? '').trim())
            && confirmable(k, String(current ?? '').trim());
          const wide = (k === 'timing' && usage.mode === 'custom') || (k === 'dose' && topical && amount.mode === 'custom');
          return (
            <div key={k} className={`flex min-w-0 flex-col gap-2 ${wide ? 'col-span-2' : ''}`}>
              {renderField(k, label)}
              {showConfirm && (
                <ValueConfirm checked={confirmed[k]} label={fieldLabel(editing, k, label)} onChange={(on) => setConfirmed((c) => ({ ...c, [k]: on }))} />
              )}
            </div>
          );
        })}
      </div>
      <div className="flex flex-wrap items-center gap-2 border-t border-line pt-4">
        {onDelete && (
          <button type="button" onClick={onDelete} className="-ml-2 mr-auto inline-flex min-h-11 items-center gap-1.5 rounded-md px-2 text-14 font-medium text-danger hover:bg-danger-soft">
            <Trash2 size={18} strokeWidth={1.75} aria-hidden />
            이 약 빼기
          </button>
        )}
        <div className="ml-auto flex gap-2">
          <Button variant="secondary" className="h-11 px-4 text-15" onClick={onCancel}>취소</Button>
          <Button type="submit" className="h-11 px-5 text-15">저장</Button>
        </div>
      </div>
    </form>
  );
}

/** 약 카드 — 바탕 surface, 테두리, 모서리 14. 고치는 중에는 브랜드 테두리 */
export function MedCard({ med, onChange, onRemove, onEditingChange, onKpicLink, docWithAnd = '처방전과', docName = '처방전' }) {
  const [editing, setEditing] = useState(!!med.isNew);
  const cardRef = useRef(null);
  const editRef = useRef(null);
  const restoreFocus = useRef(false);

  useEffect(() => {
    onEditingChange?.(med.id, editing);
    return () => onEditingChange?.(med.id, false);
  }, [med.id, editing, onEditingChange]);

  useEffect(() => {
    if (med.isNew) cardRef.current?.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }, [med.isNew]);

  useEffect(() => {
    if (!editing && restoreFocus.current) {
      editRef.current?.focus();
      restoreFocus.current = false;
    }
  }, [editing]);

  const close = () => {
    restoreFocus.current = true;
    setEditing(false);
  };
  const cancel = () => (med.isNew ? onRemove() : close());
  const save = (next) => {
    onChange(withAsNeededEdit(med, withNameEdit(med, next)));
    close();
  };

  // 흐릿하게 읽혔거나 채워야 할 칸, 확인하지 않은 자동 보정 이름이 있으면 카드 왼쪽에 노란 띠를 둘러요.
  const namePending = needsNameCheck(med);
  const routePending = needsRouteCheck(med);
  const asNeededPending = needsAsNeededCheck(med);
  const low = namePending || routePending || asNeededPending || med.nameLow || missingUnit(med) || medFields.some(([k]) => needsFieldCheck(med[k]) || isMissing(med, k));
  return (
    <li
      ref={cardRef}
      data-name-pending={namePending || undefined}
      data-route-pending={routePending || undefined}
      data-asneeded-pending={asNeededPending || undefined}
      className={`relative flex min-w-0 scroll-mt-24 flex-col gap-3 px-4 pb-4 pt-3 lg:px-5 ${
        editing ? 'bg-surface ring-2 ring-inset ring-brand' : low ? 'bg-surface before:absolute before:inset-y-0 before:left-0 before:w-1 before:bg-mark' : 'bg-surface'
      }`}
    >
      {editing ? (
        <MedEdit med={med} onSave={save} onCancel={cancel} onDelete={med.isNew ? undefined : onRemove} onKpicLink={onKpicLink} />
      ) : (
        <MedView
          med={med}
          onEdit={() => setEditing(true)}
          editRef={editRef}
          docWithAnd={docWithAnd}
          docName={docName}
          onChooseName={(choice) => onChange(chooseName(med, choice))}
          onChooseRoute={(routeChoice) => onChange({ ...med, routeChoice })}
          onChooseAsNeeded={(choice) => onChange(chooseAsNeeded(med, choice))}
        />
      )}
    </li>
  );
}

/** 약 카드 목록 + 빠진 약 추가 버튼. 모바일·데스크톱 같은 모양이고, 값 칸만 폭에 따라 2칸/4칸 */
export function MedList({ meds, onChange, onAdd, onRemove, onEditingChange, docWithAnd, docName }) {
  // 약학정보원 바로가기가 보이는 카드가 있을 때만 '참고만' 문구를 목록 위에 한 번 보여 줘요.
  const [kpicIds, setKpicIds] = useState(() => new Set());
  const trackKpicLink = useCallback((id, shown) => {
    setKpicIds((previous) => {
      if (previous.has(id) === shown) return previous;
      const next = new Set(previous);
      if (shown) next.add(id);
      else next.delete(id);
      return next;
    });
  }, []);
  return (
    <section aria-label="약 목록" className="flex flex-col gap-3">
      {kpicIds.size > 0 && <p className="text-13 text-muted">{KPIC_NOTICE}</p>}
      <ul className="flex flex-col divide-y divide-line overflow-hidden rounded-xl border border-line bg-surface empty:hidden">
        {meds.map((m) => (
          <MedCard key={m.id} med={m} onChange={onChange} onRemove={() => onRemove(m.id)} onEditingChange={onEditingChange} onKpicLink={trackKpicLink} docWithAnd={docWithAnd} docName={docName} />
        ))}
      </ul>
      <button
        type="button"
        onClick={onAdd}
        className="flex min-h-13 w-full items-center justify-center gap-2 rounded-xl border border-dashed border-edge/50 px-4 py-3 text-15 font-semibold text-brand hover:border-brand/40 hover:bg-surface"
      >
        <Plus size={20} strokeWidth={2} aria-hidden />
        빠진 약 추가하기
      </button>
    </section>
  );
}
