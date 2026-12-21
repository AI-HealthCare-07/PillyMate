import { Modal } from '../ui/Modal.jsx';
import { GuardianCodeForm } from './GuardianCodeForm.jsx';

/** 만 14세 미만 아이를 등록한 직후 메일로 받은 인증번호를 넣는 창. 닫아도 아이 정보 편집의 '동의 관리'에서 넣을 수 있어요. */
export function GuardianCodeModal({ child, onClose, onConfirmed }) {
  return (
    <Modal
      open={Boolean(child)}
      onClose={onClose}
      title="법정대리인 확인"
      description={child ? `${child.name}를(을) 등록했어요. 메일로 받은 인증번호를 넣으면 처방을 올릴 수 있어요.` : ''}
      className="max-w-[480px]"
    >
      {child && (
        <div className="flex flex-col gap-3 p-5">
          <GuardianCodeForm child={child} justSent onConfirmed={() => onConfirmed(child)} />
          <p className="text-13 text-muted">지금 하지 않아도 돼요. 나중에 아이 정보 편집의 '동의 관리'에서 입력할 수 있어요.</p>
        </div>
      )}
    </Modal>
  );
}
