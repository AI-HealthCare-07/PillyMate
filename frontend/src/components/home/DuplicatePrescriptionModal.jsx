import { useState } from 'react';
import { guardianIdOf } from '../../api/authSession.js';
import { dateParts } from '../../state/records.jsx';
import { Button } from '../ui/Button.jsx';
import { usePresence } from '../ui/usePresence.js';
import { Modal } from '../ui/Modal.jsx';
import { DialogActions } from '../ui/DialogActions.jsx';

const dismissed = new Set();
const DOC_NAME = { PRESCRIPTION: '처방전', PILL_BAG: '약봉투' };

function alreadyDismissed(key, guardianId) {
  if (dismissed.has(key)) return true;
  try {
    return guardianId && localStorage.getItem(key) === '1';
  } catch {
    return false;
  }
}

export function DuplicatePrescriptionModal({ childId, groups, onReview, children }) {
  const guardianId = guardianIdOf();
  // 처방 순서가 바뀌어도 같은 묶음은 한 번만 알려요.
  const pending = groups.map((courses) => {
    const ids = courses.map((c) => c.id).sort();
    const key = `pillymate.duplicate.${JSON.stringify([guardianId, childId, ids])}`;
    return { key, courses };
  }).filter(({ key }) => !alreadyDismissed(key, guardianId));
  if (!pending.length) return children;

  const keys = pending.map(({ key }) => key).sort();
  return (
    <DuplicateDialog
      key={JSON.stringify(keys)}
      courses={pending.flatMap((group) => group.courses)}
      onDismiss={(remember) => {
        for (const key of keys) {
          dismissed.add(key);
          if (remember && guardianId) {
            try {
              localStorage.setItem(key, '1');
            } catch {
              // 저장이 막히면 새로고침 전까지만 기억해요.
            }
          }
        }
      }}
      onReview={onReview}
    >
      {children}
    </DuplicateDialog>
  );
}

function DuplicateDialog({ courses, onDismiss, onReview, children }) {
  const [open, setOpen] = useState(true);
  const [mounted] = usePresence(open);
  const [remember, setRemember] = useState(false);
  const close = () => {
    onDismiss(remember);
    setOpen(false);
  };

  // 모달이 사라진 뒤에만 확인 전 처방을 알려요.
  if (!mounted) return children;
  return (
    <Modal open={open} onClose={close} title="같은 처방이 두 번 등록된 것 같아요" className="[&_h2]:whitespace-normal">
      <div className="flex flex-col gap-4 p-5">
        <p className="text-15">같은 날·같은 병원의 같은 처방이 두 번 등록돼 있을 수 있어요. 두 번 먹이지 않도록 건강기록에서 확인해 주세요.</p>
        <ul className="flex flex-col gap-2">
          {courses.map((course) => {
            const { month, day } = dateParts(course.start);
            return (
              <li key={course.id} className="break-words rounded-xl border border-line px-4 py-3">
                <p className="text-15 font-semibold">{course.title}</p>
                <p className="text-13 text-muted">
                  {[`${month}월 ${day}일`, course.hospital, DOC_NAME[course.sourceType]].filter(Boolean).join(' · ')}
                </p>
              </li>
            );
          })}
        </ul>
        <label className="flex min-h-11 cursor-pointer items-center gap-2 text-14">
          <input type="checkbox" className="size-5 shrink-0 accent-brand" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
          일부러 등록했어요. 이 처방은 다시 알리지 않기
        </label>
        <DialogActions>
          <Button onClick={() => { close(); onReview(); }}>건강기록에서 확인하기</Button>
          <Button variant="secondary" onClick={close}>닫기</Button>
        </DialogActions>
      </div>
    </Modal>
  );
}
