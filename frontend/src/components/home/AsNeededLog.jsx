import { useCallback, useEffect, useMemo, useState } from 'react';
import { Check, Clock, Pill } from 'lucide-react';
import { fetchPrescriptionDetail } from '../../api/prescriptionRecords.js';
import { deleteAsNeededDose, fetchAsNeededDoses, recordAsNeededDose } from '../../api/asNeededDoses.js';
import { medKey, shiftDays } from '../../state/records.jsx';
import { AlertDialog } from '../ui/AlertDialog.jsx';
import { Button } from '../ui/Button.jsx';
import { EfficacyBadge } from '../rx/EfficacyBadge.jsx';

const firstNumber = (text) => Number(String(text ?? '').match(/\d+/)?.[0] ?? 0);

/** 처방이 오늘 먹는 기간 안인지 — 처방일부터 가장 긴 약의 날짜 수만큼(날짜 수가 없으면 처방일 하루). */
function coversToday(visit, today) {
  const days = Math.max(1, ...visit.meds.map((m) => firstNumber(m.days)));
  return visit.date <= today && today < shiftDays(visit.date, days);
}

/** ISO 시각 → '오후 3:20' (한국 시간) */
const clock = (iso) => new Date(iso).toLocaleTimeString('ko-KR', { hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Seoul' });

/** 지난 시간(분) → '2시간 10분' */
function elapsedText(minutes) {
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  if (h === 0) return `${m}분`;
  return m ? `${h}시간 ${m}분` : `${h}시간`;
}

/** 처방의 하루 최대 횟수·간격과 오늘 기록을 비교한 안내. 막지는 않고 알려만 줘요. */
function cautionOf(med, logs, now) {
  const last = logs.at(-1);
  if (med.maxDaily && logs.length >= med.maxDaily) {
    return `오늘 처방의 하루 최대 횟수(${med.maxDaily}번)만큼 먹였어요.`;
  }
  if (last && med.minIntervalHours) {
    const minutes = Math.max(0, Math.floor((now - new Date(last.taken_at)) / 60_000));
    if (minutes < med.minIntervalHours * 60) {
      return `마지막으로 먹인 지 ${elapsedText(minutes)} 지났어요. 처방 간격은 ${med.interval}이에요.`;
    }
  }
  return '';
}

/**
 * 홈 — 필요할 때 먹는 약(필요시 약)을 먹인 기록. 오늘 먹는 기간인 처방의 필요시 약마다 카드를 보여요.
 * '먹였어요'를 누르면 창으로 한 번 더 묻고 지금 시각으로 남겨요. 하루 최대 횟수·간격은 처방 내용으로 알려만 줘요.
 * 필요시 약을 찾지 못했지만 가이드에 필요시 안내 글이 있으면 그 글만 보여요(fallbackText).
 */
export function AsNeededLog({ childId, visits, guides, today, now, fallbackText }) {
  const [meds, setMeds] = useState([]);
  const [logs, setLogs] = useState([]);
  const [asking, setAsking] = useState(null); // { action: 'take' | 'undo', med, log? }
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const current = useMemo(
    () => visits.filter((v) => !v.status && v.prescriptionId && coversToday(v, today)),
    [visits, today],
  );
  const currentKey = current.map((v) => v.prescriptionId).join(',');

  // 오늘 먹는 처방의 상세에서 필요시 약(약 번호·하루 최대 횟수)을 골라요. 간격은 가이드의 처방 표기를 써요.
  useEffect(() => {
    let cancelled = false;
    if (!current.length) {
      setMeds([]);
      return undefined;
    }
    Promise.all(current.map((visit) => fetchPrescriptionDetail(visit.prescriptionId).then((detail) => ({ visit, detail }))))
      .then((rows) => {
        if (cancelled) return;
        setMeds(rows.flatMap(({ visit, detail }) => {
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
            };
          });
        }));
      })
      .catch(() => { if (!cancelled) setMeds([]); });
    return () => { cancelled = true; };
    // guides는 처방이 같으면 내용이 같아서 처방 목록이 바뀔 때만 다시 받아요.
  }, [currentKey]);

  const loadLogs = useCallback(async () => {
    const rows = await fetchAsNeededDoses(childId, { from: today, to: today });
    setLogs(rows ?? []);
  }, [childId, today]);

  useEffect(() => {
    if (!meds.length) return;
    loadLogs().catch((e) => setError(e.message));
  }, [meds.length, loadLogs]);

  if (!meds.length) {
    if (!fallbackText) return null;
    return (
      <section className="flex flex-col gap-2.5">
        <h2 className="text-17 font-bold">필요할 때 먹는 약</h2>
        <p className="flex items-start gap-2.5 rounded-2xl border border-line bg-surface px-4 py-3.5 text-14 shadow-lift">
          <Clock size={18} strokeWidth={1.75} className="mt-0.5 shrink-0 text-muted" aria-hidden />
          {fallbackText}
        </p>
      </section>
    );
  }

  const logsOf = (med) => logs.filter((l) => l.prescription_id === med.prescriptionId && l.medication_id === med.medicationId);

  const confirm = async () => {
    if (!asking || busy) return;
    const { action, med, log } = asking;
    setBusy(true);
    setError('');
    try {
      if (action === 'take') await recordAsNeededDose(med.prescriptionId, med.medicationId);
      else await deleteAsNeededDose(log.log_id);
      setAsking(null);
      await loadLogs();
    } catch (e) {
      setAsking(null);
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const askingCaution = asking?.action === 'take' ? cautionOf(asking.med, logsOf(asking.med), now) : '';

  return (
    <section className="flex flex-col gap-2.5" aria-labelledby="as-needed-title">
      <div className="flex flex-col gap-0.5">
        <h2 id="as-needed-title" className="text-17 font-bold">필요할 때 먹는 약</h2>
        <p className="text-13 text-muted">열이 나거나 아플 때 먹인 시각을 남겨 두면 다음에 먹일 때 참고할 수 있어요.</p>
      </div>
      <ul className="flex flex-col gap-2.5">
        {meds.map((med) => {
          const todayLogs = logsOf(med);
          const last = todayLogs.at(-1);
          const caution = cautionOf(med, todayLogs, now);
          const rule = [med.dose && `1회 ${med.dose}`, med.interval && `${med.interval} 간격`, med.maxDaily && `하루 ${med.maxDaily}번까지`]
            .filter(Boolean)
            .join(' · ');
          return (
            <li key={med.key} className="flex flex-col gap-3 rounded-2xl border border-line bg-surface p-4 shadow-lift">
              <div className="flex items-start gap-2.5">
                <Pill size={16} className="mt-[3px] shrink-0 text-muted" aria-hidden />
                <div className="flex min-w-0 flex-1 flex-col gap-1">
                  <span className="flex flex-wrap items-center gap-x-1.5 gap-y-1">
                    <span className="min-w-0 break-words text-15 font-semibold">{med.name}</span>
                    <EfficacyBadge med={med} />
                  </span>
                  {rule && <span className="text-13 text-muted">{rule}</span>}
                </div>
              </div>
              <p className="rounded-xl bg-paper px-3.5 py-2.5 text-14">
                <span className="font-semibold">오늘 {todayLogs.length}번 먹였어요</span>
                {last && <span className="text-muted"> · 마지막 {clock(last.taken_at)}{last.checked_by_label ? ` (${last.checked_by_label})` : ''}</span>}
              </p>
              {caution && <p className="text-13 font-medium text-terra-ink">{caution}</p>}
              <div className="flex flex-wrap gap-2">
                <Button className="h-11 min-w-0 flex-1 gap-1.5" disabled={busy} onClick={() => setAsking({ action: 'take', med })}>
                  <Check size={18} aria-hidden />먹였어요
                </Button>
                {last && (
                  <Button variant="secondary" className="h-11 px-4" disabled={busy} onClick={() => setAsking({ action: 'undo', med, log: last })}>
                    마지막 기록 취소
                  </Button>
                )}
              </div>
            </li>
          );
        })}
      </ul>
      {error && <p role="alert" className="text-14 text-danger">{error}</p>}

      <AlertDialog
        open={Boolean(asking)}
        title={asking?.action === 'undo' ? '마지막 기록을 취소할까요?' : `${asking?.med.name ?? ''} 먹였나요?`}
        description={asking?.action === 'undo'
          ? `${asking ? clock(asking.log.taken_at) : ''}에 먹였다고 남긴 기록을 지워요.`
          : `지금 시각(${clock(now.toISOString())})으로 기록해요. 함께 돌보는 보호자에게도 보여요.`}
      >
        {askingCaution && (
          <p className="rounded-xl bg-med-terra-soft px-4 py-3 text-14 text-med-terra-ink">
            {askingCaution} 더 먹여도 될지 헷갈리면 병원이나 약국에 물어봐 주세요.
          </p>
        )}
        <div className="flex flex-col gap-2">
          {asking?.action === 'undo' ? (
            <Button variant="danger" className="w-full" disabled={busy} onClick={confirm}>기록 취소하기</Button>
          ) : (
            <Button className="w-full gap-1.5" disabled={busy} onClick={confirm}><Check size={18} aria-hidden />먹였어요</Button>
          )}
          <Button variant="secondary" className="w-full" disabled={busy} onClick={() => setAsking(null)}>
            {asking?.action === 'undo' ? '그대로 두기' : '아직 안 먹였어요'}
          </Button>
        </div>
      </AlertDialog>
    </section>
  );
}
