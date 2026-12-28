import { useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { fetchHomeMedications, fetchHomeMedicationTips } from '../../api/homeMedications.js';
import { fetchMedicationInteractions } from '../../api/medicationInteractions.js';
import { InteractionCard } from '../home/MedicationInteractions.jsx';
import { GUIDE_CARD, GuideSources, TipList } from './guide.jsx';
import { useRetryWhileFailed } from '../../state/useRetryWhileFailed.js';

/** 이 처방과 집 약에 관한 결과만 남겨요(다른 처방끼리의 결과는 홈에서 봐요). */
function forThisGuide(result, prescriptionId) {
  const here = (m) => m.source === 'home' || m.prescription_id === prescriptionId;
  return {
    ...result,
    interactions: (result.interactions ?? []).filter((x) => here(x.a) && here(x.b) && (x.a.source === 'home' || x.b.source === 'home')),
    unchecked: (result.unchecked ?? []).filter(here),
  };
}

/** 집 약들의 주의점에 쓴 출처 — 같은 주소는 한 번만. */
function sourcesOf(tipsById) {
  const byTitle = new Map();
  Object.values(tipsById).forEach((t) => t.tips.forEach((x) => byTitle.set(x.source_title, { id: x.source_title, title: x.source_title, url: x.source_url })));
  return [...byTitle.values()];
}

/** 집 약 하나와 주의점. 이 약 성분의 안내가 없거나 받아 오지 못했으면 제품 설명서를 보라고 해요. */
function HomeMed({ med, tips, tipsState }) {
  return (
    <li className="flex flex-col gap-2 py-3.5 first:pt-0 last:pb-0">
      <h3 className="break-words text-16 font-semibold">{med.name}</h3>
      {tips?.tips.length > 0 && <TipList items={tips.tips.map((t) => t.text)} />}
      {tipsState !== 'loading' && !tips?.has_ingredient_tips && (
        <p className="text-15">이 약의 주의할 점은 아직 정리된 내용이 없어요. 제품 설명서를 확인해 주세요.</p>
      )}
    </li>
  );
}

/**
 * 복약 가이드의 '집에서 함께 쓰는 약'.
 * 가이드는 만들 때의 처방으로 저장돼요. 집 약은 나중에 적거나 그만 먹일 수 있어서, 가이드를 열 때마다 지금 목록과 확인 결과를 받아 와요.
 * 주의점도 저장하지 않고 열 때마다 받아요. 얼마나 자주 쓰는지 앱이 몰라서 횟수·간격은 서버가 빼고 줘요.
 * 그래서 이미 만든 가이드도 다시 만들 필요가 없어요. 쓰는 중인 집 약이 없으면 children만 보여요.
 * children은 같은 카드 위쪽에 둘 내용(약 먹일 때 챙길 것)이에요.
 */
export function GuideHomeMeds({ childId, prescriptionId, version, onEdit, children }) {
  const [meds, setMeds] = useState([]);
  const [failed, setFailed] = useState(false);
  const [check, setCheck] = useState({ state: 'loading', result: null });
  const [tips, setTips] = useState({ state: 'loading', byId: {} });
  const retry = useRetryWhileFailed(failed || tips.state === 'error' || check.state === 'error');

  // 아이·처방이 바뀌면 비우고 시작해요. 다른 보호자가 집 약을 바꿔 다시 받을 때는 지금 보이는 것을 둔 채 받아요.
  useEffect(() => {
    setMeds([]);
    setFailed(false);
    setCheck({ state: 'loading', result: null });
    setTips({ state: 'loading', byId: {} });
  }, [childId, prescriptionId]);

  useEffect(() => {
    let cancelled = false;
    fetchHomeMedications(childId)
      .then((rows) => {
        const active = rows.filter((m) => m.active);
        if (cancelled) return undefined;
        setFailed(false);
        setMeds(active);
        if (!active.length) return undefined;
        fetchHomeMedicationTips(childId)
          .then((rows) => { if (!cancelled) setTips({ state: 'done', byId: Object.fromEntries(rows.map((t) => [t.home_medication_id, t])) }); })
          .catch(() => { if (!cancelled) setTips((prev) => ({ state: 'error', byId: prev.byId })); });
        // 목록이 바뀌었을 수 있어요. 새 약을 확인하기 전에 지난 결과로 '찾지 못했어요'라고 말하지 않아요.
        setCheck((prev) => ({ state: 'loading', result: prev.result }));
        // 식약처 조회는 처음에 몇 초 넘게 걸려요. 바로 알 수 있는 같은 성분 결과를 먼저 보여 주고, 다 확인되면 바꿔요.
        // 먼저 받은 결과가 이미 다 확인된 것이면(받아 둔 결과가 있으면) 다시 묻지 않아요.
        return fetchMedicationInteractions(childId, { cachedOnly: true })
          .catch(() => null)
          .then((quick) => {
            if (cancelled) return undefined;
            if (quick?.dur_checked) {
              setCheck({ state: 'done', result: forThisGuide(quick, prescriptionId) });
              return undefined;
            }
            if (quick) setCheck({ state: 'loading', result: forThisGuide(quick, prescriptionId) });
            return fetchMedicationInteractions(childId)
              .then((data) => { if (!cancelled) setCheck({ state: 'done', result: forThisGuide(data, prescriptionId) }); })
              .catch(() => { if (!cancelled) setCheck((prev) => ({ state: 'error', result: prev.result })); });
          });
      })
      .catch(() => { if (!cancelled) setFailed(true); });
    return () => { cancelled = true; };
  }, [childId, prescriptionId, version, retry]);

  if (!meds.length) {
    return (
      <div className={GUIDE_CARD}>
        {children}
        {failed && <p className="text-14 text-muted">집에서 함께 쓰는 약을 불러오지 못했어요. 홈에서 확인해 주세요.</p>}
      </div>
    );
  }
  const { state, result } = check;
  // 비교할 약이 둘은 있어야 '찾지 못했어요'라고 말해요(견줄 약이 없으면 서버는 DUR을 조회하지 않아요).
  const clear = state === 'done' && result.dur_checked && result.checked_count > 1 && !result.interactions.length && !result.unchecked.length;
  return (
    <>
      <div className={GUIDE_CARD}>
        {children}
        <section className="flex flex-col gap-2" aria-labelledby="guide-home-meds">
          <div className="flex items-center justify-between gap-3">
            <h2 id="guide-home-meds" className="text-18 font-bold lg:text-20">집에서 함께 쓰는 약</h2>
            <button type="button" onClick={onEdit} className="-mr-2 inline-flex min-h-11 shrink-0 items-center rounded-md px-2 text-14 font-semibold text-brand hover:underline">홈에서 고치기</button>
          </div>
          <div className="flex flex-col gap-3 border-t border-line pt-4">
            <ul className="flex flex-col divide-y divide-line">
              {meds.map((m) => <HomeMed key={m.home_medication_id} med={m} tips={tips.byId[m.home_medication_id]} tipsState={tips.state} />)}
            </ul>
            <p role="status" className="text-14 text-ink empty:hidden">
              {state === 'loading' && (
                <span className="flex items-start gap-2 rounded-md bg-brand-soft px-3 py-2.5">
                  <RefreshCw size={18} strokeWidth={2} className="mt-0.5 shrink-0 animate-spin text-brand [animation-duration:2s]" aria-hidden />
                  <span>처방 약과 함께 써도 되는지 식약처 정보로 확인하고 있어요. 처음에는 10초 넘게 걸릴 수 있어요.</span>
                </span>
              )}
              {state === 'error' && '처방 약과 함께 써도 되는지 확인하지 못했어요. 쓰기 전에 약사에게 확인해 주세요.'}
              {clear && '이 처방 약과 겹치는 성분, 식약처 DUR 병용금기, 효능군 중복은 찾지 못했어요. 문제가 없다는 뜻은 아니니 궁금하면 약사에게 확인해 주세요.'}
            </p>
            <p className="text-13 text-muted">처방받은 약이 아니라서 쓰는 양과 방법은 여기에 없어요. 제품 설명서를 보거나 약사에게 확인해 주세요.</p>
            <GuideSources sources={sourcesOf(tips.byId)} />
          </div>
        </section>
      </div>
      <InteractionCard result={result} checking={state !== 'done'} />
    </>
  );
}
