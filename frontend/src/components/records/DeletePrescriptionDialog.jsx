import { useRef, useState } from 'react';
import { AlertDialog } from '../ui/AlertDialog.jsx';
import { Button } from '../ui/Button.jsx';
import { useLastOpen } from '../ui/usePresence.js';
import { dateParts, useRecords } from '../../state/records.jsx';
import { forgetPrescriptionDrafts } from '../../screens/fe2Draft.js';
import { DialogActions } from '../ui/DialogActions.jsx';

/** 처방 기록 삭제 확인 — 건강기록 탭(S-07)과 가이드 탭이 같이 써요. 처방 삭제 API(13번)로 가이드까지 함께 지워요. */

export const DOC_NAME = { PRESCRIPTION: '처방전', PILL_BAG: '약봉투' };

/** 올린 시각 'YYYY-MM-DDTHH:mm…' → '12월 1일 13:49 올림'. 같은 날·같은 병원 처방을 서로 구분하는 데 써요. */
export function uploadedLabel(iso) {
  const m = String(iso ?? '').match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/);
  return m ? `${Number(m[2])}월 ${Number(m[3])}일 ${m[4]}:${m[5]} 올림` : '';
}

/** 서버 처방 기록 지우기 확인 — 지우면 약·복약 일정·가이드도 함께 사라지고 되돌릴 수 없어요. */
export function DeletePrescriptionDialog({ visit: current, onClose }) {
  const { deletePrescription } = useRecords();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  // 닫힐 때도 다른 다이얼로그처럼 사라지는 움직임을 보이도록, 닫히는 동안 마지막 처방 내용을 그대로 그려요.
  const open = Boolean(current);
  const visit = useLastOpen(open, current);
  // 확인 버튼을 빠르게 두 번 눌러도 삭제 요청은 한 번만 보내요.
  const busyRef = useRef(false);
  if (!visit) return null;

  const { month, day } = dateParts(visit.date);
  const close = () => {
    setError('');
    onClose();
  };
  const confirm = async () => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setError('');
    try {
      await deletePrescription(visit);
      // 서버에서 지운 뒤에만 그 처방의 임시 데이터(확정 전 고친 값, 처방 올리기의 사진 연결·작성 값, 가이드 연결 번호)를 지워요.
      // 실패하면 위에서 오류가 나서 여기까지 오지 않아요(임시 데이터도 그대로).
      forgetPrescriptionDrafts(visit.prescriptionId);
      close();
    } catch (e) {
      setError(e.message || '처방 기록을 지우지 못했어요. 잠시 후 다시 시도해 주세요.');
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  };
  // 같은 날·같은 병원 처방이 여러 건이어도 어떤 기록인지 알 수 있게 문서 종류·병명·약 개수·올린 시각을 함께 보여요.
  const which = [
    DOC_NAME[visit.sourceType] ?? '처방',
    visit.title,
    `약 ${visit.meds.length}개`,
    visit.status ? '확인 전' : null,
    uploadedLabel(visit.uploadedAt),
  ].filter(Boolean).join(' · ');

  return (
    <AlertDialog
      onClose={close}
      closeDisabled={busy}
      open={open}
      title="이 처방 기록을 지울까요?"
      description={`${month}월 ${day}일 ${visit.hospital} — ${which}. 약 목록, 복약 일정과 복약 기록, 알림, 복약 가이드도 함께 지워지고 되돌릴 수 없어요.`}
    >
      {error && <p role="alert" className="text-13 text-danger">{error}</p>}
      <DialogActions>
        <button
          type="button"
          onClick={confirm}
          disabled={busy}
          className="inline-flex h-13 w-full items-center justify-center rounded-lg bg-danger px-5 text-16 font-semibold text-white transition-opacity disabled:opacity-60"
        >
          {busy ? '지우는 중…' : '지우기'}
        </button>
        <Button variant="secondary" className="w-full" onClick={close} disabled={busy}>
          취소
        </Button>
      </DialogActions>
    </AlertDialog>
  );
}
