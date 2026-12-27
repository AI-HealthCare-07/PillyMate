import { createPortal } from 'react-dom';
import { Check, UserPlus } from 'lucide-react';
import { doseSummary } from '../../data/doseSummary.js';
import { groupBySlot, useRecords, useToday } from '../../state/records.jsx';
import { useSelectedChild } from '../../state/selectedChild.jsx';
import { Button } from '../ui/Button.jsx';
import { Modal } from '../ui/Modal.jsx';
import { Avatar } from '../ui/misc.jsx';
import { useAddChildConsent } from './AddChildConsent.jsx';

function ChildChoices({ onClose }) {
  const { childList, childId, selectChild, status, loadError, refreshChildren } = useSelectedChild();
  const { dosesOn, serverLoaded, serverError } = useRecords();
  const today = useToday();

  return (
    <>
      {status === 'error' ? (
        <div className="flex flex-col items-center gap-2">
          <p role="alert" className="text-15 text-danger">{loadError || '불러오기 실패'}</p>
          <Button variant="secondary" className="h-11" onClick={refreshChildren}>다시 불러오기</Button>
        </div>
      ) : !childList.length && (
        <p className="py-4 text-center text-15 text-muted">
          {status === 'ready' ? '등록된 아이가 없어요.' : '아이 목록을 불러오고 있어요.'}
        </p>
      )}
      <ul className="flex flex-col gap-2">
        {childList.map((c) => {
          const selected = c.id === childId;
          const summary = doseSummary(groupBySlot(dosesOn(c.id, today)), { loaded: serverLoaded, error: serverError });
          return (
            <li key={c.id}>
              <button
                type="button"
                aria-pressed={selected}
                onClick={() => {
                  selectChild(c.id);
                  onClose();
                }}
                className={`flex w-full items-center gap-3 rounded-xl border p-4 text-left ${selected ? 'border-brand bg-brand-soft' : 'border-line hover:bg-paper'}`}
              >
                <Avatar name={c.name} gender={c.gender} size={40} />
                <span className="flex min-w-0 flex-1 flex-col gap-0.5 break-words">
                  <span className="flex flex-wrap items-center gap-x-2">
                    <span className="text-17 font-semibold">{c.name}</span>
                    {selected && (
                      <span className="inline-flex items-center gap-1 text-13 font-semibold text-brand">
                        <Check size={16} strokeWidth={2.5} aria-hidden />선택됨
                      </span>
                    )}
                  </span>
                  <span className="text-14 text-muted">{[c.age, c.weight].filter(Boolean).join(' · ')}</span>
                  <span className={`text-14 ${c.allergy ? 'font-semibold text-danger' : 'text-muted'}`}>{c.allergy || '알레르기 없음'}</span>
                  {summary && <span className="mt-1 text-14 font-semibold text-brand">{summary}</span>}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </>
  );
}

export function ChildSwitchSheet({ open, onClose, go }) {
  const addFlow = useAddChildConsent(go);
  const { canAddChild } = useSelectedChild();
  // 상단 바의 흐림 효과가 모달 크기를 제한하지 않도록 두 창 모두 바깥에 그려요.
  return createPortal(
    <>
      <Modal open={open} onClose={onClose} title="누구의 약을 볼까요?">
        <div className="flex flex-col gap-4 p-5">
          <ChildChoices onClose={onClose} />
          {canAddChild && (
            <Button variant="secondary" className="gap-2" onClick={() => { onClose(); addFlow.start(); }}>
              <UserPlus size={18} aria-hidden />아이 추가하기
            </Button>
          )}
        </div>
      </Modal>
      {addFlow.modal}
    </>,
    document.body,
  );
}
