import { shiftDays, todayKey, useRecords } from '../../state/records.jsx';
import { useUnsaved } from '../../state/unsaved.js';
import { AlertDialog } from '../ui/AlertDialog.jsx';
import { Button } from '../ui/Button.jsx';
import { DialogActions } from '../ui/DialogActions.jsx';
import { OverlapWarning, clock, dayOf, monthDay } from './OverlapWarning.jsx';

/** 가장 최근 기록으로 묻는 말 — '집 해열제를 오후 3:20에 먹였어요. 그래도 체크할까요?' */
function question([latest]) {
  const what = latest.source === 'home' ? '집 해열제' : '필요할 때 쓰는 해열제';
  const today = todayKey();
  const day = dayOf(latest.taken_at);
  const date = day === today ? '' : day === shiftDays(today, -1) ? '어제 ' : `${monthDay(latest.taken_at)} `;
  return `${what}를 ${date}${clock(latest.taken_at)}에 먹였어요. 그래도 체크할까요?`;
}

/**
 * 예정된 약을 '먹였어요'로 체크할 때 같은 해열 성분의 집 약·필요할 때 먹는 약 기록이 있으면 되묻는 창(막지는 않아요).
 * 예정된 약끼리는 묻지 않아요.
 * 홈·알림창 어디에서 눌러도 떠야 해서 앱에 한 번만 두고, 물을 내용은 records.jsx가 넘겨요.
 * paused: 푸시의 아이를 확인하거나 안내하는 동안 — 답을 기다리는 채로 창만 숨겨요.
 */
export function DoseOverlapDialog({ paused = false }) {
  const { overlapAsk, answerOverlap } = useRecords();
  useUnsaved('아직 답하지 않은 복약 체크', Boolean(overlapAsk));
  return (
    <AlertDialog
      open={Boolean(overlapAsk) && !paused}
      onClose={() => answerOverlap(false)}
      title={overlapAsk ? question(overlapAsk.overlaps) : ''}
      description={overlapAsk ? `${overlapAsk.childName}의 ${overlapAsk.slot} 약: ${overlapAsk.names.join(', ')}` : ''}
    >
      {overlapAsk && (
        <OverlapWarning
          overlaps={overlapAsk.overlaps}
          today={todayKey()}
          now={overlapAsk.askedAt}
          advice="더 먹여도 될지 헷갈리면 병원이나 약국에 물어봐 주세요."
        />
      )}
      <DialogActions className="shrink-0">
        <Button className="w-full" onClick={() => answerOverlap(true)}>그래도 체크하기</Button>
        <Button variant="secondary" className="w-full" data-autofocus onClick={() => answerOverlap(false)}>체크하지 않기</Button>
      </DialogActions>
    </AlertDialog>
  );
}
