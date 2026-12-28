import { useEffect, useState } from 'react';
import { AlertTriangle, ChevronRight, Info } from 'lucide-react';
import { fetchMedicationInteractions } from '../../api/medicationInteractions.js';
import { Button } from '../ui/Button.jsx';
import { Modal } from '../ui/Modal.jsx';
import { CheckFailedRow } from './AllergyWarnings.jsx';
import { useRetryWhileFailed } from '../../state/useRetryWhileFailed.js';
import { durTabooDescription, durTabooGuidance } from './interactionCopy.js';

/** 약 → '세토펜현탁액 (소아과)' — 어느 처방의 약인지(집 약이면 '집에서 쓰는 약') 함께 보여요. */
const medKey = (m) => (m.source === 'home' ? `h${m.home_medication_id}` : `m${m.medication_id}`);

const medLabel = (m) => {
  const from = m.source === 'home' ? '집에서 쓰는 약' : m.title || m.hospital_name;
  return from ? `${m.name} (${from})` : m.name;
};

/** 같은 두 처방·같은 종류는 한 줄로 모아요(금기 사유가 여러 개여도 한 번). */
function groupFindings(interactions) {
  const map = new Map();
  for (const x of interactions) {
    const key = `${x.kind}|${medKey(x.a)}|${medKey(x.b)}`;
    const row = map.get(key) ?? { ...x, reasons: [], conditions: [], hasUnconditional: false };
    if (!x.condition) row.hasUnconditional = true;
    if (x.reason && !row.reasons.includes(x.reason)) row.reasons.push(x.reason);
    if (x.condition && !row.conditions.includes(x.condition)) row.conditions.push(x.condition);
    map.set(key, row);
  }
  return [...map.values()];
}

const TITLE = {
  dur_taboo: '식약처 DUR 병용금기 약이에요',
  same_ingredient: '같은 성분이 들어 있어요',
  efficacy_duplicate: '같은 효능의 약이 겹쳐요',
};

function bodyOf(x) {
  if (x.kind === 'dur_taboo') {
    return durTabooDescription(x);
  }
  if (x.kind === 'same_ingredient') {
    return `두 약에 같은 성분(${x.ingredients.join(', ')})이 있어요. 함께 먹이면 그 성분을 더 많이 먹게 될 수 있으니 약사에게 확인해 주세요.`;
  }
  return `식약처 DUR에서 같은 효능군(${x.effect_name})으로 묶인 약이에요. 함께 먹여도 되는지 약사에게 확인해 주세요.`;
}

/** 이미 창으로 보여 준 내용. 약 정보라 브라우저에 저장하지 않아서, 새로고침하면 한 번 더 보여요. */
const shownFindings = new Set();

/** 확인 결과에서 화면에 보일 것만 골라요. 보일 것이 없으면 null */
function contentOf(result, checking = false) {
  if (!result) return null;
  const findings = groupFindings(result.interactions ?? []);
  const unchecked = result.unchecked ?? [];
  const durMissed = !checking && result.dur_checked === false && result.checked_count > 1;
  if (!findings.length && !durMissed && !unchecked.length) return null;
  return { findings, unchecked, durMissed, taboo: findings.some((x) => x.kind === 'dur_taboo') };
}

/**
 * 홈: 지금 먹는 처방끼리 같은 성분·DUR 병용금기·효능군 중복을 알려요.
 * 서로 다른 병원·처방의 약과 집에서 먹이는 약끼리 봐요(같은 처방 안은 처방할 때 확인해요). 확인할 것이 없으면 아무것도 보이지 않아요.
 * 확인하지 못한 약이 있으면 찾은 조합이 없어도 '문제없음'과 구별되게 알려요.
 * 확인을 받지 못했고 보여 줄 이전 안내도 없으면 그렇다고 알리고 다시 확인할 수 있게 해요.
 * 겹치는 약이 처음 확인되거나 내용이 바뀌면 창이 한 번 뜨고, 홈에는 다시 여는 한 줄이 남아요.
 * refreshKey가 바뀌면(처방이 늘거나 줄면) 다시 물어봐요.
 */
export function MedicationInteractions({ childId, refreshKey }) {
  const [loaded, setLoaded] = useState({ childId: null, result: null });
  const [failed, setFailed] = useState(false);
  const [tries, setTries] = useState(0);
  const [retrying, setRetrying] = useState(false);
  const retry = useRetryWhileFailed(failed);

  useEffect(() => {
    if (!childId) return undefined;
    let cancelled = false;
    // 같은 아이를 다시 확인할 때는 지금 카드를 둔 채 받아요(다른 보호자가 바꿀 때마다 깜빡이지 않게).
    fetchMedicationInteractions(childId)
      .then((result) => {
        if (cancelled) return;
        setFailed(false);
        setRetrying(false);
        setLoaded({ childId, result });
      })
      // 확인을 못 해도 홈은 그대로 써요. 같은 아이의 경고는 지우지 않고 다시 받아요.
      .catch(() => {
        if (cancelled) return;
        setFailed(true);
        setRetrying(false);
        setLoaded((prev) => (prev.childId === childId ? prev : { childId, result: null }));
      });
    return () => { cancelled = true; };
  }, [childId, refreshKey, retry, tries]);

  const content = contentOf(loaded.childId === childId ? loaded.result : null);
  const signature = content?.findings.length
    ? `${childId}|${content.findings.map((x) => `${x.kind}:${medKey(x.a)}:${medKey(x.b)}`).sort().join(',')}`
    : '';
  const [openFor, setOpenFor] = useState(null); // 창을 연 아이

  useEffect(() => {
    if (!signature || shownFindings.has(signature)) return;
    // 다른 창이 열려 있거나 무언가 적는 중이면 끼어들지 않아요. 한 줄은 그대로 보여요.
    if (document.querySelector('[aria-modal="true"]') || document.activeElement?.matches('input, textarea, select')) return;
    shownFindings.add(signature);
    setOpenFor(childId);
  }, [signature, childId]);

  // 확인을 못 받았는데 보여 줄 안내가 없으면 '문제없음'으로 보이지 않게 알려요. 전에는 겹치는 약이 없었어도 그 뒤에 약이 바뀌었을 수 있어요.
  if (failed && loaded.childId === childId && !content) {
    return (
      <CheckFailedRow retrying={retrying} onRetry={() => { setRetrying(true); setTries((n) => n + 1); }}>함께 먹는 약을 확인하지 못했어요.</CheckFailedRow>
    );
  }
  if (!content) return null;
  const { findings, unchecked, taboo } = content;
  const summary = findings.length
    ? `확인할 조합 ${findings.length}건`
    : unchecked.length ? '확인하지 못한 약이 있어요' : '식약처 DUR 병용금기를 확인하지 못했어요';
  const close = () => setOpenFor(null);

  return (
    <>
      <button
        type="button"
        onClick={() => setOpenFor(childId)}
        aria-haspopup="dialog"
        className={`flex items-center gap-3.5 rounded-2xl border p-4 text-left xl:p-5 ${taboo ? 'border-danger/40 bg-danger-soft' : 'border-line bg-surface shadow-card hover:bg-paper'}`}
      >
        {taboo && (
          <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-surface text-danger" aria-hidden>
            <AlertTriangle size={22} strokeWidth={1.75} />
          </span>
        )}
        <span className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className={`text-16 font-bold ${taboo ? 'text-danger' : ''}`}>함께 먹는 약 확인</span>
          <span className="text-13 text-muted">{summary}</span>
        </span>
        <ChevronRight size={20} aria-hidden className="shrink-0 text-muted" />
      </button>
      <Modal open={openFor === childId} onClose={close} title="함께 먹는 약 확인">
        <div className="flex flex-col gap-3 p-5">
          <InteractionDetails content={content} />
          <Button className="mt-1" onClick={close}>확인했어요</Button>
        </div>
      </Modal>
    </>
  );
}

/**
 * 확인 결과 카드 — 홈과 복약 가이드(집에서 함께 쓰는 약)가 같이 써요.
 * checking: 아직 다 확인하기 전 결과라 '확인하지 못했어요' 안내를 빼요(부르는 쪽이 확인 중이라고 알려요).
 */
export function InteractionCard({ result, checking = false }) {
  const content = contentOf(result, checking);
  if (!content) return null;
  const { taboo } = content;
  return (
    <section
      role={taboo ? 'alert' : 'status'}
      aria-labelledby="interaction-title"
      className={`flex flex-col gap-3 rounded-2xl border p-4 xl:p-5 ${taboo ? 'border-danger/40 bg-danger-soft' : 'border-line bg-surface shadow-lift'}`}
    >
      <h2 id="interaction-title" className={`flex items-center gap-2 text-16 font-bold ${taboo ? 'text-danger' : ''}`}>
        <AlertTriangle size={20} strokeWidth={2} aria-hidden className={taboo ? '' : 'text-warn'} />
        함께 먹는 약 확인
      </h2>
      <InteractionDetails content={content} />
    </section>
  );
}

/** 겹치는 조합과 확인하지 못한 것 — 카드와 창이 같이 써요. */
function InteractionDetails({ content }) {
  const { findings, unchecked, durMissed } = content;
  const durGuidance = durTabooGuidance(findings);
  return (
    <>
      {findings.length > 0 && (
        <ul className="flex flex-col gap-2.5">
          {findings.map((x) => (
            <li key={`${x.kind}|${medKey(x.a)}|${medKey(x.b)}`} className="flex flex-col gap-1 rounded-xl bg-surface px-3.5 py-3 ring-1 ring-inset ring-line">
              <span className={`text-15 font-bold ${x.kind === 'dur_taboo' ? 'text-danger' : ''}`}>{TITLE[x.kind]}</span>
              <span className="text-14 font-semibold">{medLabel(x.a)} + {medLabel(x.b)}</span>
              <span className="text-14 text-ink">{bodyOf(x)}</span>
              {x.reasons.length > 0 && <span className="text-13 text-muted">식약처 금기 사유: {x.reasons.join(' / ')}</span>}
              {x.conditions.length > 0 && (
                <span className="text-13 text-muted">조건: {x.conditions.join(' / ')}. 적힌 조건에 해당하는지 의사나 약사에게 확인해 주세요.</span>
              )}
            </li>
          ))}
        </ul>
      )}
      {durMissed && (
        <p className="flex items-start gap-2 text-13 text-muted">
          <Info size={16} aria-hidden className="mt-0.5 shrink-0" />
          지금은 식약처 DUR 병용금기를 확인하지 못했어요. 같은 성분만 확인한 결과예요. 잠시 뒤 다시 열어 주세요.
        </p>
      )}
      {unchecked.length > 0 && (
        <p className="flex items-start gap-2 text-14">
          <Info size={16} aria-hidden className="mt-0.5 shrink-0 text-muted" />
          <span>
            어떤 약인지 정하지 못해 확인하지 못한 약이 있어요: {unchecked.map(medLabel).join(', ')}. 문제가 없다는 뜻이 아니니, 다른 약과 함께 먹여도 되는지 약사에게 확인해 주세요.
          </span>
        </p>
      )}
      {durGuidance ? (
        <div className="flex flex-col gap-2 rounded-xl border border-danger/40 bg-surface p-3">
          <p className="text-14 font-semibold">{durGuidance.consult}</p>
          <p className="text-13 text-danger">{durGuidance.emergency}</p>
          <p className="text-12 text-muted">식약처 의약품안전사용서비스(DUR) 정보를 바탕으로 한 안내예요.</p>
        </div>
      ) : (
        <p className="text-12 text-muted">식약처 의약품안전사용서비스(DUR) 정보를 바탕으로 한 안내예요. 약을 끊거나 바꾸기 전에 의사·약사와 상의해 주세요.</p>
      )}
    </>
  );
}
