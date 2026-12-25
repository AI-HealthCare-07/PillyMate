import { shiftDays, toKey } from '../../state/records.jsx';
import { DialogNotice } from '../ui/DialogNotice.jsx';

/** ISO 시각 → '오후 3:20' (한국 시간) */
export const clock = (iso) => new Date(iso).toLocaleTimeString('ko-KR', { hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Seoul' });

export const dayOf = (iso) => toKey(new Date(iso));

export const monthDay = (iso) => new Date(iso).toLocaleDateString('ko-KR', { month: 'long', day: 'numeric', timeZone: 'Asia/Seoul' });

/** 지난 시간(분) → '2시간 10분' */
export function elapsedText(minutes) {
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  if (h === 0) return `${m}분`;
  return m ? `${h}시간 ${m}분` : `${h}시간`;
}

export function SourceTag({ home }) {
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

/** 확인 창 안의 '같은 성분을 먹인 기록' 안내. overlaps는 서버 경고(409)의 겹친 기록이에요. */
export function OverlapWarning({ overlaps, today, now, advice }) {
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
