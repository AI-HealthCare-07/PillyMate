import { useEffect, useState } from 'react';
import { Copy, ExternalLink } from 'lucide-react';
import { Button } from '../ui/Button.jsx';
import { Modal } from '../ui/Modal.jsx';
import { AlertDialog } from '../ui/AlertDialog.jsx';
import { Tag } from '../ui/misc.jsx';
import { CONSENT_ITEMS, CONSENT_VERSION, CheckRow } from './AddChildConsent.jsx';
import { agreeHealthConsent, childConsentPathOf, createChildConsentLink, withdrawHealthConsent } from '../../api/childConsents.js';
import { GuardianCodeForm } from './GuardianCodeForm.jsx';
import { DialogActions } from '../ui/DialogActions.jsx';
import { useUnsaved } from '../../state/unsaved.js';

/** '2026-12-31' → '12월 31일' */
const monthDay = (iso) => {
  const [, m, d] = String(iso).split('-').map(Number);
  return `${m}월 ${d}일`;
};

/** 서버 시각(+09:00) → '12월 11일 오후 3:20' */
const dateTime = (iso) =>
  new Date(iso).toLocaleString('ko-KR', { month: 'long', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Seoul' });

/**
 * 아이 편집 화면의 '동의 관리' — 주보호자(OWNER)에게만 보여요.
 * - 만 14세 미만 아이: 법정대리인 확인 — 가입 이메일로 받은 인증번호 입력(시행령 제17조의2)
 * - 만 14세 이상 아이: 아이 본인 동의 받기(1회용 링크. 문자는 보내지 않아요 — 복사해서 전하거나 이 기기에서 바로 열어요)
 * - 건강정보(민감정보) 동의 철회(제37조) — 철회하면 서버가 처방·가이드·복약 기록·직접 남긴 건강기록·집에서 쓰는 약·투약의뢰서·알레르기·특이사항을 바로 지워요
 * - 철회한 뒤 다시 동의
 * onChanged()는 아이 목록(동의 상태)을 다시 받고, onHealthWithdrawn()은 화면에 남은 기록을 비워요.
 * 철회하면 편집 폼이 지워진 알레르기·특이사항으로 다시 그려져서, 안내 문구(notice)는 부모가 들고 있어요.
 */
export function ChildConsentPanel({ child, onChanged, onHealthWithdrawn, notice = '', setNotice = () => {} }) {
  const [linkOpen, setLinkOpen] = useState(false);
  const [withdrawAsk, setWithdrawAsk] = useState(false);
  const [agreeOpen, setAgreeOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const state = child.consent;
  if (child.role !== 'OWNER' || !state) return null;

  const needsChild = state.child_consent_required && !state.child_agreed;
  const confirmed = async (next) => {
    await onChanged();
    setNotice(next?.health_agreed === false
      ? '법정대리인 확인을 마쳤어요. 건강정보 처리에도 동의해야 처방을 올릴 수 있어요.'
      : '법정대리인 확인을 마쳤어요. 이제 처방을 올릴 수 있어요.');
  };
  const withdraw = async () => {
    setBusy(true);
    setError('');
    try {
      await withdrawHealthConsent(child.id);
      onHealthWithdrawn();
      await onChanged();
      setNotice('건강정보 동의를 철회했어요. 처방·복약 가이드·복약 기록·직접 남긴 건강기록·집에서 쓰는 약·투약의뢰서·알레르기·특이사항을 지웠어요.');
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
      setWithdrawAsk(false);
    }
  };

  return (
    <section className="flex flex-col gap-3 rounded-2xl border border-line bg-surface p-5 shadow-lift lg:p-6" aria-labelledby="consent-heading">
      <h2 id="consent-heading" className="text-16 font-semibold">동의 관리</h2>
      <ul className="flex flex-col gap-2 text-15">
        <li className="flex items-center gap-2">
          <span className="min-w-0 flex-1">건강정보(민감정보) 처리</span>
          {state.health_agreed ? <Tag tone="ok">동의함</Tag> : <Tag tone="danger">철회함</Tag>}
        </li>
        {!state.child_consent_required && (
          <li className="flex items-center gap-2">
            <span className="min-w-0 flex-1">법정대리인 확인 (이메일 인증)</span>
            {state.guardian_confirmed ? <Tag tone="ok">확인함</Tag> : <Tag tone="warn">확인 필요</Tag>}
          </li>
        )}
        {state.child_consent_required && (
          <li className="flex items-center gap-2">
            <span className="min-w-0 flex-1">아이 본인 동의 (만 14세 이상)</span>
            {state.child_agreed ? <Tag tone="ok">동의함</Tag> : <Tag tone="warn">필요</Tag>}
          </li>
        )}
      </ul>
      {needsChild && (
        <p className="rounded-lg bg-mark-soft px-3.5 py-3 text-14 text-mark-ink">
          {child.name}는(은) 만 14세 이상이라 아이 본인의 동의도 필요해요.{' '}
          {state.grace_until && state.can_register_prescription
            ? <b>{monthDay(state.grace_until)}까지 받아 주세요.</b>
            : <b>아이가 동의하기 전까지 새 처방을 올릴 수 없어요.</b>}{' '}
          지금까지의 기록은 그대로 볼 수 있어요.
        </p>
      )}
      {state.guardian_confirm_required && (
        <>
          <p className="rounded-lg bg-mark-soft px-3.5 py-3 text-14 text-mark-ink">
            <b>확인 전에는 새 처방을 올릴 수 없어요.</b>
          </p>
          <GuardianCodeForm child={child} onConfirmed={confirmed} />
        </>
      )}
      {notice && <p role="status" className="rounded-lg bg-brand-soft px-3.5 py-3 text-14 font-medium text-brand">{notice}</p>}
      {error && <p role="alert" className="rounded-lg border border-danger/30 bg-danger-soft px-3.5 py-3 text-14 font-medium text-danger">{error}</p>}
      <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
        {needsChild && state.health_agreed && <Button onClick={() => setLinkOpen(true)}>아이 동의 받기</Button>}
        {!state.health_agreed && <Button variant="secondary" onClick={() => { setNotice(''); setAgreeOpen(true); }}>건강정보 처리에 다시 동의하기</Button>}
      </div>
      {state.health_agreed && (
        <button
          type="button"
          onClick={() => { setNotice(''); setWithdrawAsk(true); }}
          // 철회는 자주 누를 버튼이 아니라 눈에 덜 띄게 회색 글자로 둬요. 누르면 확인 창에서 빨간 버튼으로 한 번 더 물어요.
          className="-ml-1 inline-flex min-h-11 items-center self-start rounded-md px-1 text-14 font-medium text-muted underline-offset-2 hover:text-ink hover:underline"
        >
          건강정보 동의 철회하기
        </button>
      )}

      <ChildLinkModal key={linkOpen ? 'open' : 'closed'} open={linkOpen} child={child} onClose={() => { setLinkOpen(false); onChanged(); }} />
      <HealthAgainModal
        key={agreeOpen ? 'agree-open' : 'agree-closed'}
        open={agreeOpen}
        child={child}
        onClose={() => setAgreeOpen(false)}
        onDone={async () => {
          setAgreeOpen(false);
          await onChanged();
          setNotice('건강정보 처리에 다시 동의했어요.');
        }}
      />
      <AlertDialog
        onClose={() => setWithdrawAsk(false)}
        closeDisabled={busy}
        open={withdrawAsk}
        title="건강정보 동의를 철회할까요?"
        description={`철회하면 ${child.name}의 처방·복약 가이드·복약 기록·복약 알림·직접 남긴 건강기록·집에서 쓰는 약·투약의뢰서·처방전 사진·알레르기·특이사항을 바로 지우고 되돌릴 수 없어요. 백업에는 최대 5일 남아요. 이름·생년월일 같은 아이 정보는 남고, 다시 동의하기 전까지 처방을 올리거나 건강기록·집에서 쓰는 약을 남길 수 없어요.`}
      >
        <DialogActions>
          <button
            type="button"
            disabled={busy}
            onClick={withdraw}
            className="inline-flex h-13 w-full items-center justify-center rounded-lg bg-danger px-5 text-16 font-semibold text-on-brand transition-colors hover:bg-danger-hover disabled:cursor-not-allowed disabled:bg-sunk disabled:text-muted"
          >
            {busy ? '철회하는 중…' : '철회하고 지우기'}
          </button>
          <Button variant="secondary" className="w-full" disabled={busy} onClick={() => setWithdrawAsk(false)}>취소</Button>
        </DialogActions>
      </AlertDialog>
    </section>
  );
}

/** 아이 본인 동의 링크 — 열 때 새 링크를 만들어요(예전 링크는 서버에서 바로 만료). 문자는 보내지 않아요. */
function ChildLinkModal({ open, child, onClose }) {
  const [link, setLink] = useState(null);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);
  useUnsaved('아이에게 보낼 동의 링크', open && Boolean(link) && !child.consent?.child_agreed);
  useEffect(() => {
    if (!open) return undefined;
    let alive = true;
    createChildConsentLink(child.id)
      .then((data) => alive && setLink(data))
      .catch((e) => alive && setError(e.message));
    return () => { alive = false; };
  }, [open, child.id]);
  const url = link ? `${window.location.origin}${childConsentPathOf(link.token)}` : '';
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
    } catch {
      setError('복사하지 못했어요. 주소를 길게 눌러 직접 복사해 주세요.');
    }
  };
  return (
    <Modal open={open} onClose={onClose} title={`${child.name} 본인 동의 받기`} description="만 14세 이상은 아이가 직접 동의해야 해요" className="max-w-[480px]">
      <div className="flex flex-col gap-4 p-5 text-15">
        <ol className="flex list-decimal flex-col gap-1.5 pl-5 text-14 text-muted">
          <li>아래 링크를 아이에게 직접 전하거나, 이 기기에서 아이가 바로 열어요.</li>
          <li>아이가 개인정보·건강정보 동의를 하나씩 읽고 체크해요.</li>
          <li>동의를 마치면 이 화면의 동의 상태가 바뀌어요.</li>
        </ol>
        {error && <p role="alert" className="rounded-lg border border-danger/30 bg-danger-soft px-3.5 py-3 text-14 font-medium text-danger">{error}</p>}
        {!link && !error && <p className="text-14 text-muted">링크를 만들고 있어요.</p>}
        {link && (
          <>
            <input readOnly value={url} aria-label="아이 동의 링크" onFocus={(e) => e.target.select()} className="h-11 w-full rounded-md border border-edge/50 bg-paper px-3 text-14" />
            <p className="text-13 text-muted">
              <b className="text-ink">{dateTime(link.expires_at)}까지, 한 번만</b> 쓸 수 있어요. 다른 사람에게 보내지 마세요. 링크를 다시 만들면 이 링크는 바로 쓸 수 없게 돼요.
            </p>
            <DialogActions>
              <Button className="flex-1" onClick={copy}>
                <Copy size={17} strokeWidth={2} className="mr-1.5" aria-hidden />{copied ? '복사했어요' : '링크 복사'}
              </Button>
              <Button variant="secondary" className="flex-1" onClick={() => window.open(childConsentPathOf(link.token), '_blank', 'noopener')}>
                <ExternalLink size={17} strokeWidth={2} className="mr-1.5" aria-hidden />이 기기에서 열기
              </Button>
            </DialogActions>
          </>
        )}
        <Button variant="secondary" onClick={onClose}>닫기</Button>
      </div>
    </Modal>
  );
}

/** 철회한 뒤 다시 동의 — 등록할 때와 같은 건강정보 동의 문구를 보여 주고 따로 체크받아요. */
function HealthAgainModal({ open, child, onClose, onDone }) {
  const health = CONSENT_ITEMS.find((item) => item.key === 'healthInfo');
  const [checked, setChecked] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const save = async () => {
    setSaving(true);
    setError('');
    try {
      await agreeHealthConsent(child.id, CONSENT_VERSION);
      await onDone();
    } catch (e) {
      setError(e.message);
      setSaving(false);
    }
  };
  return (
    <Modal open={open} onClose={onClose} title={health.title} description={`${child.name}의 처방을 다시 올리려면 동의가 필요해요`} className="max-w-[480px]">
      <div className="flex flex-col gap-4 p-5">
        <ul className="flex list-disc flex-col gap-1.5 rounded-lg bg-paper py-3 pl-7 pr-3.5 text-13 text-muted">
          {health.detail.map((line) => (
            <li key={line.text} className={`break-keep ${line.important ? 'font-semibold text-ink' : ''}`}>
              <span className="font-semibold text-ink">{line.label}</span>
              <span className="mx-1 text-faint" aria-hidden>·</span>
              {line.text}
            </li>
          ))}
        </ul>
        {child.consent?.child_consent_required && (
          <p className="text-13 text-muted">만 14세 이상이라 보호자 동의 뒤에 아이 본인의 동의도 다시 받아야 해요.</p>
        )}
        <CheckRow checked={checked} onChange={setChecked} className="rounded-xl border border-line px-4 py-3">
          <span className="text-15"><span className="mr-1 font-semibold text-brand">[필수]</span>건강정보 처리에 동의해요</span>
        </CheckRow>
        {error && <p role="alert" className="rounded-lg border border-danger/30 bg-danger-soft px-3.5 py-3 text-14 font-medium text-danger">{error}</p>}
        <DialogActions className="border-t border-line pt-4 sm:[&>button]:flex-none sm:[&>button]:px-5">
          <Button disabled={!checked || saving} onClick={save}>{saving ? '저장하는 중…' : '동의하기'}</Button>
          <Button variant="secondary" onClick={onClose}>취소</Button>
        </DialogActions>
      </div>
    </Modal>
  );
}
