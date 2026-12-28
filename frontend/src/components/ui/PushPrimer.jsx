import { useEffect, useState } from 'react';
import { Bell, Share, SquarePlus } from 'lucide-react';
import { guardianIdOf } from '../../api/authSession.js';
import { enablePush, pushStatus, PushApiError } from '../../api/webPush.js';
import { Button } from './Button.jsx';
import { MascotIllustration } from './illustrations.jsx';
import { Modal } from './Modal.jsx';
import { refreshPush } from './PushOptIn.jsx';
import { DialogActions } from './DialogActions.jsx';

/** 방금 만든 가이드에서만, 이 기기의 보호자마다 한 번씩 알림을 안내해요. */
export function PushPrimer({ times }) {
  const [support, setSupport] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const guardianId = guardianIdOf();
    if (!guardianId) return;
    const key = `pillymate.pushPrimerSeen.${guardianId}`;
    let cancelled = false;

    async function check() {
      try {
        if (localStorage.getItem(key)) return;
        const status = await pushStatus();
        if (cancelled) return;
        const canAsk = status.support === 'supported' && status.permission === 'default' && !status.subscribed;
        if (!canAsk && status.support !== 'ios-install') return;
        // 상태를 기다리는 동안 다른 탭에서 먼저 열었을 수도 있어요.
        if (localStorage.getItem(key)) return;
        localStorage.setItem(key, '1');
        setSupport(status.support);
      } catch {
        // 알림 상태를 확인하지 못하거나 안내 여부를 저장할 수 없으면 열지 않아요.
      }
    }

    check();
    return () => { cancelled = true; };
  }, []);

  const close = () => setSupport(null);
  const enable = async () => {
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      await enablePush();
      refreshPush();
      close();
    } catch (failure) {
      setError(failure instanceof PushApiError ? failure.message : '알림을 켜지 못했어요. 잠시 후 다시 시도해 주세요.');
    } finally {
      setBusy(false);
    }
  };

  const needsInstall = support === 'ios-install';
  return (
    <Modal open={Boolean(support)} onClose={close} title="약 먹일 시간을 알려 드릴까요?">
      <div className="flex flex-col gap-5 p-5">
        <div className="flex items-center gap-3 rounded-xl bg-mark-soft p-4">
          <MascotIllustration className="size-16 shrink-0" />
          <div>
            <p className="text-14 font-medium text-muted">이 처방의 알림 시각</p>
            <p className="mt-1 break-keep text-18 font-bold text-brand">{times.join(' · ')}</p>
          </div>
        </div>
        {needsInstall ? (
          <div className="flex flex-col gap-2">
            <p className="text-16 font-semibold">홈 화면에 추가하면 알림을 받을 수 있어요.</p>
            <ol className="flex list-decimal flex-col gap-1.5 pl-5 text-15 text-muted">
              <li>사파리에서 <Share size={16} className="inline" aria-hidden /> 공유를 눌러요.</li>
              <li><SquarePlus size={16} className="inline" aria-hidden /> 홈 화면에 추가를 눌러요.</li>
              <li>홈 화면에서 PillyMate를 열고 MY에서 알림을 켜 주세요.</li>
            </ol>
          </div>
        ) : (
          <p className="text-15 text-muted">다음 창에서 허용을 누르면 화면을 닫아도 약 먹일 시간에 알려 드려요.</p>
        )}
        {error && <p role="alert" className="text-14 text-danger">{error}</p>}
        <DialogActions>
          {!needsInstall && (
            <Button onClick={enable} disabled={busy} className="gap-2">
              <Bell size={19} aria-hidden />{busy ? '켜는 중…' : '알림 받기'}
            </Button>
          )}
          <Button variant="secondary" onClick={close}>나중에 할게요</Button>
        </DialogActions>
      </div>
    </Modal>
  );
}
