import { useState } from 'react';
import { AlertTriangle } from 'lucide-react';
import { Button } from '../components/ui/Button.jsx';
import { Field } from '../components/ui/Field.jsx';
import { AlertDialog } from '../components/ui/AlertDialog.jsx';
import { AppShell, Body, PageHero } from '../components/ui/layout.jsx';
import { CheckRow } from '../components/child/AddChildConsent.jsx';
import { withdrawAccount } from '../api/account.js';
import { finishWithdrawal } from '../api/authSession.js';
import { DialogActions } from '../components/ui/DialogActions.jsx';
import { BACKUP_RETENTION_NOTICE } from '../data/privacy.js';

// 아이 삭제(children.jsx DeleteChildModal)와 같은 빨간 버튼
const DANGER_BUTTON =
  'inline-flex h-13 items-center justify-center rounded-lg bg-danger px-5 text-16 font-semibold text-on-brand transition-colors hover:bg-danger-hover disabled:cursor-not-allowed disabled:bg-sunk disabled:text-muted';

const DELETED = [
  '보호자 계정(이메일, 이름, 연락처)',
  '등록한 모든 아이 정보(체중, 알레르기 포함)',
  '처방과 약 목록, 복약 가이드',
  '복약 기록과 복약 알림 설정',
  '서버에 남아 있는 처방전, 약봉투 원본 사진',
];

/**
 * 회원 탈퇴 — 지워지는 정보 안내 → 지금 비밀번호 + 동의 → 마지막 확인(AlertDialog) → 서버 삭제.
 * 성공하면 이 브라우저의 로그인 정보도 지우고 로그인 화면으로 가요(finishWithdrawal).
 * 비밀번호가 틀리면(400) 이 화면에 남아 다시 입력할 수 있어요.
 */
export function WithdrawScreen({ back, onTab }) {
  const [password, setPassword] = useState('');
  const [agreed, setAgreed] = useState(false);
  const [asking, setAsking] = useState(false);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState('');
  const ready = Boolean(password) && agreed && !working;

  const withdraw = async () => {
    setWorking(true);
    setError('');
    try {
      await withdrawAccount(password);
      finishWithdrawal();
    } catch (failure) {
      setAsking(false);
      setWorking(false);
      setError(failure.message);
    }
  };

  return (
    <AppShell onTab={onTab} showTabs={false} hero={<PageHero title="회원 탈퇴" onBack={() => back('home')} />}>
      <Body className="!pt-0">
        <div className="flex flex-col gap-5 rounded-2xl border border-line bg-surface p-5 shadow-lift lg:p-6">
          <div role="note" className="flex flex-col gap-3">
            <div className="flex items-center gap-3">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-danger-soft text-danger" aria-hidden>
                <AlertTriangle size={20} strokeWidth={2} />
              </span>
              <p className="min-w-0 flex-1 text-16 font-bold text-danger">탈퇴하면 아래 정보가 모두 바로 지워지고 되살릴 수 없어요</p>
            </div>
            <ul className="flex list-disc flex-col gap-1 pl-5 text-14">
              {DELETED.map((item) => <li key={item}>{item}</li>)}
            </ul>
            <p className="text-13 text-muted">
              {BACKUP_RETENTION_NOTICE} 같은 이메일로 다시 가입할 수 있지만, 새 계정으로 만들어지고 지운 기록은 돌아오지 않아요. 공통 약 정보는 계정과 관계없어 그대로예요.
            </p>
          </div>
          <form
            className="flex flex-col gap-5 border-t border-line pt-5"
            onSubmit={(e) => {
              e.preventDefault();
              if (ready) setAsking(true);
            }}
          >
            <Field
              label="본인 확인을 위해 지금 비밀번호를 입력해 주세요"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => { setPassword(e.target.value); setError(''); }}
              placeholder="비밀번호"
              error={error || undefined}
            />
            <CheckRow checked={agreed} onChange={setAgreed} className="text-15">
              <span>위 정보가 모두 지워지고 되살릴 수 없다는 것을 확인했어요.</span>
            </CheckRow>
            <button type="submit" className={`${DANGER_BUTTON} w-full`} disabled={!ready}>회원 탈퇴하기</button>
          </form>
        </div>
      </Body>
      <AlertDialog onClose={() => setAsking(false)} closeDisabled={working} open={asking} title="정말 탈퇴할까요?" description="계정과 아이 기록, 원본 사진이 지금 모두 지워져요. 되돌릴 수 없어요.">
        <DialogActions>
          <button type="button" className={`${DANGER_BUTTON} w-full`} disabled={working} onClick={withdraw}>
            {working ? '탈퇴하는 중' : '탈퇴하기'}
          </button>
          <Button variant="secondary" className="w-full" disabled={working} onClick={() => setAsking(false)}>취소</Button>
        </DialogActions>
      </AlertDialog>
    </AppShell>
  );
}
