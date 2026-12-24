import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Check, ChevronDown, Clock, Info, Pill } from 'lucide-react';
import { fetchPrescriptionDetail } from '../../api/prescriptionRecords.js';
import { deleteAsNeededDose, fetchAsNeededDoses, recordAsNeededDose } from '../../api/asNeededDoses.js';
import { deleteHomeMedicationDose, fetchHomeMedicationDoses, fetchUncheckedHomeDoses, fetchHomeMedications, recordHomeMedicationDose } from '../../api/homeMedications.js';
import { isTopical } from '../../api/prescriptionConfirm.js';
import { medKey, shiftDays, toKey } from '../../state/records.jsx';
import { AlertDialog } from '../ui/AlertDialog.jsx';
import { Button } from '../ui/Button.jsx';
import { EfficacyBadge } from '../rx/EfficacyBadge.jsx';
import { AllergyMedBadge, allergyWarningOf } from './AllergyWarnings.jsx';
import { efficacyOf } from '../../data/efficacy.js';
import { useRetryWhileFailed } from '../../state/useRetryWhileFailed.js';
import { DialogActions } from '../ui/DialogActions.jsx';
import { DialogNotice } from '../ui/DialogNotice.jsx';

const firstNumber = (text) => Number(String(text ?? '').match(/\d+/)?.[0] ?? 0);

/** 처방이 오늘 먹는 기간 안인지 — 처방일부터 가장 긴 약의 날짜 수만큼(날짜 수가 없으면 처방일 하루). */
function coversToday(visit, today) {
  const days = Math.max(1, ...visit.meds.map((m) => firstNumber(m.days)));
  return visit.date <= today && today < shiftDays(visit.date, days);
}

/** ISO 시각 → '오후 3:20' (한국 시간) */
const clock = (iso) => new Date(iso).toLocaleTimeString('ko-KR', { hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Seoul' });

const dayOf = (iso) => toKey(new Date(iso));

const monthDay = (iso) => new Date(iso).toLocaleDateString('ko-KR', { month: 'long', day: 'numeric', timeZone: 'Asia/Seoul' });

/** 지난 시간(분) → '2시간 10분' */
function elapsedText(minutes) {
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  if (h === 0) return `${m}분`;
  return m ? `${h}시간 ${m}분` : `${h}시간`;
}

/** 먹는 약이 아닌 것(바르는 약·패치·좌약·안약·귀약·흡입약 등) — '사용했어요'로 남겨요. */
const USED_FORMS = new Set(['OINTMENT', 'CREAM', 'EYE_DROP', 'SUPPOSITORY']);
const USED_NAME = /패치|파스|좌약|좌제|점안|안약|점이|귀약|흡입|스프레이|네뷸/;
const isUsedMed = (m) =>
  m.route === 'EXTERNAL' || USED_FORMS.has(m.dosage_form) || USED_NAME.test(m.name ?? '') || isTopical({ name: m.name, dosageForm: m.dosage_form, route: m.route });

const VERB = {
  take: { done: '먹였어요', ask: '먹였나요?', since: '먹인', notYet: '아직 안 먹였어요' },
  use: { done: '사용했어요', ask: '사용했나요?', since: '사용한', notYet: '아직 안 썼어요' },
};

/**
 * 처방의 하루 최대 횟수·간격과 기록(오래된 것부터, 어제 것 포함)을 비교한 안내. 막지는 않고 알려만 줘요.
 * 횟수는 오늘 것만 세고, 간격은 자정을 넘긴 마지막 기록도 봐요. 서버(check_limits)도 같은 것을 다시 확인해요.
 */
function cautionOf(med, logs, today, now) {
  if (med.home) return '';
  const last = logs.at(-1);
  const verb = VERB[med.verb];
  if (med.maxDaily && logs.filter((l) => dayOf(l.taken_at) === today).length >= med.maxDaily) {
    return `오늘 처방의 하루 최대 횟수(${med.maxDaily}번)만큼 ${verb.done}.`;
  }
  if (last && med.minIntervalHours) {
    const minutes = Math.max(0, Math.floor((now - new Date(last.taken_at)) / 60_000));
    if (minutes < med.minIntervalHours * 60) {
      return `마지막으로 ${verb.since} 지 ${elapsedText(minutes)} 지났어요. 처방 간격은 ${med.interval}이에요.`;
    }
  }
  return '';
}

/** 서버에서 약을 가리키는 번호(알레르기 경고, 성분 안내). 처방 약은 약 번호, 집 약은 집 약 번호예요. */
const serverIdOf = (med) => (med.home ? { homeMedicationId: med.home.home_medication_id } : { medicationId: med.medicationId });

/**
 * 같은 이름의 약이 여러 처방에 있으면 처방 이름을 짧게(tag) 붙여 고를 수 있게 해요. 그래도 같으면 순서를 붙여요.
 * label은 드롭다운·확인 창에 쓰는 글자('어린이타이레놀현탁액 (독감)'), tag는 기록 줄의 딱지예요.
 */
function withLabels(meds) {
  const byName = new Map();
  meds.forEach((m) => byName.set(medKey(m.name), [...(byName.get(medKey(m.name)) ?? []), m]));
  const tagged = meds.map((m) => {
    if (byName.get(medKey(m.name)).length < 2) return { ...m, tag: '' };
    const short = String(m.title ?? '').replace(/\s*기록$/, '').trim();
    return { ...m, tag: short.length > 8 ? `${short.slice(0, 8)}…` : short };
  });
  const seen = new Map();
  return tagged.map((m) => {
    const id = `${medKey(m.name)}|${m.tag}`;
    const same = tagged.filter((x) => `${medKey(x.name)}|${x.tag}` === id);
    if (same.length < 2) return m;
    const n = (seen.get(id) ?? 0) + 1;
    seen.set(id, n);
    return { ...m, tag: m.tag ? `${m.tag} ${n}` : `${n}` };
  }).map((m) => ({ ...m, label: m.tag ? `${m.name} (${m.tag})` : m.name }));
}

/** 약 이름 + 처방 딱지 — 딱지는 이름 옆에 붙어 다니고 중간에서 끊기지 않아요. */
function MedName({ med, fallback, className = '' }) {
  return (
    <span className={`inline-flex min-w-0 max-w-full items-center gap-1.5 ${className}`}>
      <span className="min-w-0 truncate">{med?.name ?? fallback}</span>
      {med?.tag && (
        <span className="shrink-0 whitespace-nowrap rounded-pill bg-sunk px-1.5 text-12 font-semibold text-muted">{med.tag}</span>
      )}
    </span>
  );
}

function SourceTag({ home }) {
  return (
    <span className={`shrink-0 whitespace-nowrap rounded-pill px-2 py-0.5 text-12 font-semibold ${home ? 'bg-sunk text-muted' : 'bg-brand-soft text-brand'}`}>
      {home ? '집 약' : '처방'}
    </span>
  );
}

function overlapTime(log, today, now) {
  const minutes = Math.max(0, Math.floor((now - new Date(log.taken_at)) / 60_000));
  const ago = minutes ? `${elapsedText(minutes)} 전` : '방금';
  const date = dayOf(log.taken_at) === today ? '' : `${monthDay(log.taken_at)} `;
  const time = `${ago} (${date}${clock(log.taken_at)})`;
  if (log.source !== 'scheduled') return time;
  const day = log.dose_date === today ? '' : log.dose_date === shiftDays(today, -1) ? '어제 ' : `${monthDay(log.dose_date)} `;
  return `${day}${log.slot}분, 체크한 시각 ${time}`;
}

function OverlapWarning({ overlaps, today, now, advice }) {
  const families = [...new Set(overlaps.flatMap((log) => log.ingredients))];
  return (
    <DialogNotice role="alert" title="같은 성분을 먹인 기록이 있어요">
      <p className="font-semibold">{families.join(', ')}</p>
      <ul className="flex flex-col gap-2 rounded-lg bg-surface/70 px-3 py-2.5">
        {overlaps.slice(0, 3).map((log, index) => (
          <li key={`${log.source}-${index}`}>
            <div className="flex items-start gap-1.5 font-semibold">
              <SourceTag home={log.source === 'home'} />
              <span className="min-w-0">{log.name}</span>
            </div>
            <p className="text-13 text-muted">{overlapTime(log, today, now)}, {log.checked_by_label}</p>
          </li>
        ))}
      </ul>
      {overlaps.length > 3 && <p>외 {overlaps.length - 3}건</p>}
      <p>{advice}</p>
    </DialogNotice>
  );
}

function CardTitle({ note }) {
  return (
    <div className="flex items-center gap-3.5">
      <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand" aria-hidden>
        <Pill size={22} strokeWidth={1.75} />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <h2 id="as-needed-title" className="text-16 font-bold">필요할 때 먹는 약</h2>
        {note && <p className="text-13 text-muted">{note}</p>}
      </div>
    </div>
  );
}

/**
 * 홈 — 필요할 때 먹는 약(필요시 약)을 먹인 기록. 처방의 필요시 약과 오늘 쓰는 집 약을 한 카드에서 골라 남겨요.
 * 약을 고르고 '먹였어요'(바르는 약 등은 '사용했어요')를 누르면 창으로 한 번 더 묻고 지금 시각으로 남겨요.
 * 아래에 오늘 기록을 최근 것부터 보여 주고, 줄마다 취소할 수 있어요. 하루 최대 횟수·간격에 걸리면 한 번 더 물어요.
 * 필요시 약이 없어도 칸은 늘 보여요. 가이드에 필요시 안내 글이 있으면 그 글(fallbackText), 없으면 안내만 보여요.
 * version: 다른 보호자가 바꾸면 값이 달라져 다시 받아요(records: 처방·가이드, asNeeded: 먹인 기록).
 */
export function AsNeededLog({ childId, visits, guides, today, now, version, recordsFailed, fallbackText, allergyCheck, homeMedsVersion, onOpenHomeForm }) {
  // 처방 상세를 받은 결과 — key(아이+오늘 처방)가 지금과 다르면 아직 받는 중이에요.
  const [loaded, setLoaded] = useState({ key: null, childId: null, rows: [], failed: false });
  const [homeRows, setHomeRows] = useState(null);
  const [homeFailed, setHomeFailed] = useState(false);
  const homeRetry = useRetryWhileFailed(homeFailed);
  const latestLoad = useRef(0);
  const [retry, setRetry] = useState(0);
  const [selectedKey, setSelectedKey] = useState('');
  const [logState, setLogState] = useState({ childId: null, rows: [] }); // 어제와 오늘 기록
  const [asking, setAsking] = useState(null); // { action: 'take' | 'undo', med?, log?, limit?: 서버 경고 }
  const [unchecked, setUnchecked] = useState({ key: null, names: [] }); // 창에 알릴, 성분을 확인하지 못한 먹인 약
  const uncheckedRequest = useRef(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [detailStale, setDetailStale] = useState(false); // 약을 마지막으로 받기에 실패했어요
  const [logError, setLogError] = useState(''); // 기록을 받지 못했어요(다시 받으면 지워요)
  const detailRetry = useRetryWhileFailed(detailStale);
  const logRetry = useRetryWhileFailed(Boolean(logError));

  const current = useMemo(
    () => visits.filter((v) => !v.status && v.prescriptionId && coversToday(v, today)),
    [visits, today],
  );
  const currentKey = current.map((v) => v.prescriptionId).join(',');
  const key = `${childId}|${currentKey}`;

  // 오늘 먹는 처방의 상세에서 필요시 약(약 번호·하루 최대 횟수)을 골라요.
  useEffect(() => {
    let cancelled = false;
    Promise.all(current.map((visit) => fetchPrescriptionDetail(visit.prescriptionId).then((detail) => ({ visit, detail }))))
      .then((rows) => {
        if (cancelled) return;
        setDetailStale(false);
        setLoaded({ key, childId, rows, failed: false });
      })
      // 다시 받다가 실패하면 보이던 약은 그대로 두고 잠시 뒤 다시 받아요.
      .catch(() => {
        if (cancelled) return;
        setDetailStale(true);
        setLoaded((prev) => (prev.key === key && !prev.failed ? prev : { key, childId, rows: [], failed: true }));
      });
    return () => { cancelled = true; };
  }, [key, version.records, retry, detailRetry]);

  useEffect(() => {
    let cancelled = false;
    fetchHomeMedications(childId)
      .then((rows) => {
        if (cancelled) return;
        setHomeRows(rows.filter((row) => row.active));
        setHomeFailed(false);
      })
      .catch(() => { if (!cancelled) setHomeFailed(true); });
    return () => { cancelled = true; };
  }, [childId, today, version.homeMeds, version.asNeeded, homeMedsVersion, retry, homeRetry]);

  // 간격은 가이드의 처방 표기를 써요. 가이드는 나중에 바뀔 수 있어 그릴 때마다 맞춰요.
  const prescribed = useMemo(() => withLabels(
    (loaded.childId === childId ? loaded.rows : []).flatMap(({ visit, detail }) => {
      const guide = guides.find((g) => g.visitId === visit.id);
      return (detail.medications ?? []).filter((m) => m.as_needed).map((m) => {
        const info = guide?.asNeededMeds?.find((x) => medKey(x.name) === medKey(m.name));
        return {
          key: `${detail.prescription_id}-${m.medication_id}`,
          prescriptionId: detail.prescription_id,
          medicationId: m.medication_id,
          name: m.name,
          efficacy: m.efficacy ?? null,
          dose: m.dose_per_time != null ? `${Number(m.dose_per_time)}${m.unit ?? ''}` : '',
          maxDaily: m.max_daily_count ?? null,
          interval: info?.interval ?? '',
          minIntervalHours: firstNumber(info?.interval) || null,
          title: visit.title,
          verb: isUsedMed(m) ? 'use' : 'take',
        };
      });
    }),
  ), [loaded, childId, guides]);

  const meds = useMemo(() => [
    ...prescribed,
    ...withLabels((homeRows ?? []).map((home) => ({
      key: `home-${home.home_medication_id}`,
      name: home.name,
      home,
      verb: home.external || isUsedMed({ name: home.name }) ? 'use' : 'take',
    }))),
  ], [prescribed, homeRows]);

  const loadLogs = useCallback(async () => {
    const requestId = ++latestLoad.current;
    const range = { from: shiftDays(today, -1), to: today };
    try {
      const [rx, home] = await Promise.all([fetchAsNeededDoses(childId, range), fetchHomeMedicationDoses(childId, range)]);
      if (latestLoad.current !== requestId) return;
      setLogState({ childId, rows: [
        ...rx.map((log) => ({ ...log, key: `${log.prescription_id}-${log.medication_id}`, source: 'prescription' })),
        ...home.map((log) => ({ ...log, key: `home-${log.home_medication_id}`, source: 'home' })),
      ] });
      setLogError('');
    } catch (e) {
      if (latestLoad.current === requestId) setLogError(e.message || '기록을 불러오지 못했어요.');
    }
  }, [childId, today]);

  // 창을 연 약이 사라지면(다른 보호자가 지우거나 처방이 끝남) 창을 닫아요. 남겨 두면 다른 약을 더할 때 다시 떠요.
  useEffect(() => {
    if (!asking) return;
    if (!meds.length || (asking.action === 'take' && !meds.some((m) => m.key === asking.med.key))) setAsking(null);
  }, [meds, asking]);

  useEffect(() => {
    if (meds.length) loadLogs();
  }, [meds.length, loadLogs, version.asNeeded, version.homeMeds, homeMedsVersion, logRetry]);

  const loading = loaded.key !== key || (homeRows === null && !homeFailed);
  const failed = loaded.failed || homeFailed || (recordsFailed && !current.length);
  // 집 약이 먼저 도착해도 처방을 다 받기 전에 첫 선택이 바뀌지 않게 해요.
  if (!meds.length || loaded.key === null) {
    return (
      <section className="flex flex-col gap-4 rounded-2xl border border-line bg-surface p-4 shadow-lift xl:p-5" aria-labelledby="as-needed-title">
        <CardTitle />
        {loading ? (
          <p role="status" className="text-14 text-muted">필요할 때 먹는 약을 불러오고 있어요.</p>
        ) : failed ? (
          <div role="alert" className="flex flex-wrap items-center gap-2 text-14 text-muted">
            <span className="flex-1">필요할 때 먹는 약이 있는지 확인하지 못했어요.</span>
            {(loaded.failed || homeFailed) && (
              <button type="button" onClick={() => setRetry((n) => n + 1)} className="inline-flex min-h-11 items-center rounded-md px-2 text-14 font-semibold text-ink hover:bg-paper">
                다시 불러오기
              </button>
            )}
          </div>
        ) : fallbackText ? (
          <p className="flex items-start gap-2.5 rounded-xl bg-paper px-3.5 py-3 text-14">
            <Clock size={18} strokeWidth={1.75} className="mt-0.5 shrink-0 text-muted" aria-hidden />
            {fallbackText}
          </p>
        ) : (
          <p className="rounded-xl bg-paper px-3.5 py-3 text-14 text-muted">
            지금은 필요할 때 먹는 약이 없어요. 처방에 있거나 집에 있는 약을 적으면 여기에 먹인 시각을 남길 수 있어요.
          </p>
        )}
        {!loading && !failed && (
          <Button variant="secondary" className="h-11" onClick={() => onOpenHomeForm()}>집에 있는 약 적기</Button>
        )}
      </section>
    );
  }

  const selected = meds.find((m) => m.key === selectedKey) ?? meds[0];
  const medOf = (log) => meds.find((m) => m.key === log.key);
  const logs = logState.childId === childId ? logState.rows : [];
  // 오래된 것부터 — 간격·횟수 안내는 마지막 기록과 비교해요.
  const logsOf = (med) => logs
    .filter((l) => l.key === med.key)
    .sort((a, b) => new Date(a.taken_at) - new Date(b.taken_at) || a.log_id - b.log_id);
  const newestFirst = logs.filter((l) => dayOf(l.taken_at) === today).sort((a, b) => new Date(b.taken_at) - new Date(a.taken_at));
  const summaries = meds.map((med) => ({
    med,
    count: logsOf(med).filter((l) => dayOf(l.taken_at) === today).length,
    caution: cautionOf(med, logsOf(med), today, now),
  })).filter((s) => s.count > 0);

  const rule = [selected.dose && `1회 ${selected.dose}`, selected.interval && `${selected.interval} 간격`, selected.maxDaily && `하루 ${selected.maxDaily}번까지`]
    .filter(Boolean)
    .join(' · ');
  const verb = VERB[selected.verb];
  const selectedAllergy = allergyWarningOf(allergyCheck, serverIdOf(selected));

  // 경고: 서버가 되물었으면 서버가 말한 것만(1분마다 바뀌는 화면 시각과 어긋날 수 있어요), 아니면 화면에 받아 둔 기록으로 알 수 있는 것.
  const askingCaution = asking?.action !== 'take' ? '' : asking.limit ? (asking.limit.message ?? '') : cautionOf(asking.med, logsOf(asking.med), today, now);
  // 경고를 보고 누르면 그때 본 마지막 기록 번호를 보내요. 그사이 기록이 더 생겼으면 서버가 다시 물어요.
  const seenLastLogId = asking?.limit ? asking.limit.last_log_id : askingCaution ? logsOf(asking.med).at(-1)?.log_id : undefined;
  const overlaps = asking?.limit?.overlaps ?? [];
  const advice = `더 ${asking?.med?.verb === 'use' ? '써도' : '먹여도'} 될지 헷갈리면 병원이나 약국에 물어봐 주세요.`;

  const confirm = async () => {
    if (!asking || busy) return;
    const { action, med, log } = asking;
    if (action === 'undo' && !logs.some((row) => row.source === log.source && row.log_id === log.log_id && row.can_delete === true)) {
      setAsking(null);
      setError('이 기록을 더 이상 취소할 수 없어요.');
      await loadLogs();
      return;
    }
    setBusy(true);
    setError('');
    try {
      if (action === 'take') {
        const confirmOverlap = asking.limit?.confirm_overlap;
        if (med.home) await recordHomeMedicationDose(childId, med.home.home_medication_id, { confirmOverlap });
        else await recordAsNeededDose(med.prescriptionId, med.medicationId, { confirmedLastLogId: seenLastLogId, confirmOverlap });
      } else if (log.source === 'home') {
        await deleteHomeMedicationDose(childId, log.log_id);
      } else {
        await deleteAsNeededDose(log.log_id);
      }
      setAsking(null);
      await loadLogs();
    } catch (e) {
      if (e.code === 'AS_NEEDED_LIMIT' || e.code === 'SAME_INGREDIENT') {
        setAsking({ action, med, limit: e.detail }); // 창을 둔 채 새 내용을 보여 줘요.
        await loadLogs();
      } else {
        setAsking(null);
        setError(e.message);
        if (e.status === 403 || e.status === 404) await loadLogs();
      }
    } finally {
      setBusy(false);
    }
  };

  const ask = (next) => {
    setAsking(next);
    loadLogs(); // 창을 열 때 다른 보호자가 방금 남긴 기록을 받아요.
    const requestId = ++uncheckedRequest.current;
    setUnchecked({ key: null, names: [] });
    // 안내 한 줄이라, 받지 못해도 기록은 막지 않아요.
    fetchUncheckedHomeDoses(childId, serverIdOf(next.med))
      .then(({ names }) => { if (uncheckedRequest.current === requestId) setUnchecked({ key: next.med.key, names }); })
      .catch(() => {});
  };

  const askingVerb = VERB[asking?.med?.verb ?? 'take'];
  const askingAllergy = asking?.action === 'take' ? allergyWarningOf(allergyCheck, serverIdOf(asking.med)) : null;
  // 서버 경고 '이부프로펜 알레르기: 같은 성분이…'는 앞을 제목으로, 뒤를 본문으로 나눠 보여요.
  const [allergyHead, ...allergyRest] = (askingAllergy?.reason ?? '').split(': ');
  const allergyTitle = allergyRest.length ? allergyHead : '알레르기를 확인해 주세요';
  const allergyBody = `${allergyRest.length ? allergyRest.join(': ') : allergyHead}.`;
  const undoName = asking?.action === 'undo' ? (medOf(asking.log)?.label ?? asking.log.medication_name) : '';
  // 오늘이 아니면 날짜를 붙여요.
  const lastTaken = asking?.limit?.last_taken_at && `${dayOf(asking.limit.last_taken_at) === today ? '' : `${monthDay(asking.limit.last_taken_at)} `}${clock(asking.limit.last_taken_at)}`;

  return (
    <section className="flex flex-col gap-4 rounded-2xl border border-line bg-surface p-4 shadow-lift xl:p-5" aria-labelledby="as-needed-title">
      <CardTitle note="열이 나거나 아플 때 먹인 시각을 남겨 두면 다음에 참고할 수 있어요." />

      <div className="flex flex-col gap-2">
        <div className="flex flex-col gap-2 sm:flex-row">
          {meds.length > 1 ? (
            <label className="relative min-w-0 flex-1">
              <span className="sr-only">약 고르기</span>
              <select
                value={selected.key}
                onChange={(e) => setSelectedKey(e.target.value)}
                disabled={busy}
                className="h-12 w-full min-w-0 appearance-none truncate rounded-lg border border-line bg-paper pl-3.5 pr-10 text-15 font-semibold text-ink focus:border-brand focus:outline-none"
              >
                {meds.map((m) => <option key={m.key} value={m.key}>[{m.home ? '집 약' : '처방'}] {m.label}</option>)}
              </select>
              <ChevronDown size={18} className="pointer-events-none absolute right-3.5 top-1/2 -translate-y-1/2 text-muted" aria-hidden />
            </label>
          ) : (
            <p className="flex h-12 min-w-0 shrink-0 items-center rounded-lg bg-paper px-3.5 text-15 font-semibold sm:flex-1">
              <SourceTag home={selected.home} />
              <span className="ml-1.5 truncate">{selected.label}</span>
            </p>
          )}
          <Button className="h-12 shrink-0 gap-1.5 sm:w-36" disabled={busy} onClick={() => ask({ action: 'take', med: selected })}>
            <Check size={18} aria-hidden />{verb.done}
          </Button>
        </div>
        {selected.home?.ingredient_known === false && (
          <div className="flex flex-wrap items-center gap-x-2 text-13 text-muted">
            <span>성분을 확인하지 못해 겹치는지 알 수 없어요.</span>
            <button type="button" onClick={() => onOpenHomeForm(selected.home)} className="min-h-11 font-semibold text-brand underline">
              목록에서 다시 고르기
            </button>
          </div>
        )}
        {(loaded.failed || homeFailed) && <p role="alert" className="text-13 text-muted">약 목록을 모두 불러오지 못했어요. 잠시 뒤 다시 불러올게요.</p>}
        {((!selected.home && (rule || efficacyOf(selected))) || selectedAllergy) && (
          <p className="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-13 text-muted">
            {!selected.home && <EfficacyBadge med={selected} />}
            <AllergyMedBadge check={allergyCheck} {...serverIdOf(selected)} />
            {!selected.home && rule && <span>{rule}</span>}
          </p>
        )}
      </div>

      <div className="flex flex-col gap-2.5 rounded-xl bg-paper p-3.5">
        <h3 className="text-14 font-semibold">오늘 기록</h3>
        {newestFirst.length === 0 ? (
          <p className="text-14 text-muted">오늘은 아직 기록이 없어요.</p>
        ) : (
          <>
            {summaries.length > 0 && (
              <ul className="flex flex-col gap-1">
                {summaries.map(({ med, count, caution }) => (
                  <li key={med.key} className="flex flex-col text-14">
                    <span className="flex flex-wrap items-center gap-x-1.5">
                      <SourceTag home={med.home} />
                      <MedName med={med} className="font-semibold" />
                      <span className="whitespace-nowrap">오늘 {count}번 {VERB[med.verb].done}</span>
                    </span>
                    {caution && <span className="text-13 font-medium text-terra-ink">{caution}</span>}
                  </li>
                ))}
              </ul>
            )}
            {newestFirst.some((log) => log.can_delete === false) && (
              <p className="text-13 text-muted">다른 분이 남긴 기록은 여기서 취소할 수 없어요. 주보호자에게 말해 주세요.</p>
            )}
            <ul className="flex flex-col gap-1.5" aria-label="오늘 기록 목록">
              {newestFirst.map((log) => (
                <li key={`${log.source}-${log.log_id}`} className="flex items-center gap-2 rounded-lg bg-surface py-0.5 pl-3 pr-1 text-14">
                  {/* 좁은 화면: 1줄 약 이름+딱지, 2줄 시각·누가 / 넓은 화면: 시각 · 약 · 누가 한 줄 */}
                  <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-1.5 py-1.5">
                    <span className="order-1 flex min-w-0 basis-full items-center gap-1.5 sm:order-2 sm:basis-auto">
                      <SourceTag home={log.source === 'home'} />
                      <MedName med={medOf(log)} fallback={log.medication_name} />
                    </span>
                    <span className="order-2 whitespace-nowrap font-semibold tabular-nums sm:order-1">
                      {clock(log.taken_at)}<span className="hidden font-normal text-muted sm:inline" aria-hidden> ·</span>
                    </span>
                    {log.checked_by_label && <span className="order-3 min-w-0 break-words text-muted">· {log.checked_by_label}</span>}
                  </span>
                  {log.can_delete === true && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => setAsking({ action: 'undo', log })}
                    className="min-h-11 shrink-0 rounded-md px-3 text-13 font-medium text-muted underline-offset-2 hover:text-danger hover:underline disabled:opacity-50"
                  >
                    취소
                  </button>
                  )}
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
      {(error || logError) && <p role="alert" className="text-14 text-danger">{error || logError}</p>}

      <AlertDialog
        onClose={() => setAsking(null)}
        closeDisabled={busy}
        open={Boolean(asking)}
        title={asking?.action === 'undo' ? '이 기록을 취소할까요?' : `${asking?.med?.label ?? ''} ${askingVerb.ask}`}
        description={asking?.action === 'undo'
          ? `${clock(asking.log.taken_at)}에 ${undoName} 기록을 지워요.`
          // now는 1분마다 바뀌어서, 창에 함께 뜨는 방금 기록보다 이른 시각이 보일 수 있어 여기서 새로 읽어요.
          : <><span className="block">지금 시각({clock(new Date().toISOString())})으로 기록해요.</span><span className="block">함께 돌보는 보호자에게도 보여요.</span></>}
      >
        {askingAllergy && (
          <DialogNotice tone="danger" title={allergyTitle}>
            <p>{allergyBody}<span className="block">{asking.med.verb === 'use' ? '쓰기' : '먹이기'} 전에 의사나 약사에게 꼭 확인해 주세요.</span></p>
          </DialogNotice>
        )}
        {askingCaution && (
          <DialogNotice role="alert" title="한 번 더 확인해 주세요">
            <p>{askingCaution} {!overlaps.length && advice}</p>
            {lastTaken && (
              <p className="font-semibold">마지막 기록: {lastTaken}, {asking.limit.last_checked_by_label}</p>
            )}
          </DialogNotice>
        )}
        {overlaps.length > 0 && <OverlapWarning overlaps={overlaps} today={today} now={now} advice={advice} />}
        {asking?.action === 'take' && unchecked.key === asking.med.key && unchecked.names.length > 0 && (
          <p className="flex items-start gap-2 break-keep text-13 text-muted">
            <Info size={15} aria-hidden className="mt-0.5 shrink-0" />
            <span className="min-w-0 break-words">성분을 확인하지 못한 약({unchecked.names.join(', ')})도 먹였어요. 겹치는지 알 수 없어요.</span>
          </p>
        )}
        <DialogActions className="shrink-0">
          {asking?.action === 'undo' ? (
            <Button variant="danger" className="w-full" disabled={busy} onClick={confirm}>기록 취소하기</Button>
          ) : (
            <Button className="w-full" disabled={busy} onClick={confirm}>
              {askingCaution || overlaps.length ? '그래도 기록하기' : askingVerb.done}
            </Button>
          )}
          <Button variant="secondary" className="w-full" disabled={busy} onClick={() => setAsking(null)}>
            {asking?.action === 'undo' ? '그대로 두기' : askingVerb.notYet}
          </Button>
        </DialogActions>
      </AlertDialog>
    </section>
  );
}
