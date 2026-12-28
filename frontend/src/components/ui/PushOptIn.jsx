import { useCallback, useEffect, useState } from 'react';
import { Bell, BellRing, BellOff, Share, SquarePlus } from 'lucide-react';
import { PushApiError, disablePush, enablePush, pushStatus, sendTestPush } from '../../api/webPush.js';
import { Segmented, Switch } from './misc.jsx';

/** 화면에 같이 있는 스위치(MY와 알림함)가 서로 다른 상태를 보이지 않게, 하나를 바꾸면 모두 다시 확인해요. */
const refreshers = new Set();
/** 다른 곳(가이드의 알림 안내 창)에서 알림을 켰을 때 화면의 스위치를 맞춰요. */
export const refreshPush = (except) => Promise.all([...refreshers].map((again) => again(again === except)));

/** 이 기기의 알림 상태와 켜기, 끄기, 테스트. 알림을 다루는 카드와 스위치가 같이 써요. */
function usePush() {
  const [status, setStatus] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  // 다른 곳에서 바뀌었으면 여기에 남은 안내('알림을 켰어요')는 지금 상태와 다를 수 있어서 지워요.
  const refresh = useCallback(async (own = true) => {
    if (!own) { setMessage(''); setError(''); }
    setStatus(await pushStatus().catch(() => ({ support: 'unsupported', permission: null, subscribed: false })));
  }, []);

  useEffect(() => {
    refresh();
    refreshers.add(refresh);
    return () => refreshers.delete(refresh);
  }, [refresh]);

  const run = async (action, done) => {
    if (busy) return;
    setBusy(true);
    setError('');
    setMessage('');
    try {
      await action();
      if (done) setMessage(done);
    } catch (failure) {
      setError(failure instanceof PushApiError ? failure.message : '알림 설정을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.');
    } finally {
      await refreshPush(refresh);
      setBusy(false);
    }
  };

  const test = () =>
    run(async () => {
      const result = await sendTestPush();
      if (!result?.sent) throw new PushApiError('테스트 알림을 보내지 못했어요. 알림을 끄고 다시 켜 주세요.');
    }, '테스트 알림을 보냈어요. 잠시 후 알림창을 확인해 주세요.');
  const note = (
    <>
      {message && <p className="text-13 text-ok" role="status">{message}</p>}
      {error && <p className="text-13 text-danger" role="alert">{error}</p>}
    </>
  );
  return { status, busy, run, test, note };
}

/**
 * 휴대폰 알림 받기 카드 — 사이트를 닫아도 복약 시간에 알림창으로 알림이 오게 켜요.
 * 상태마다 안내가 달라요: 켜기 전 설명 / 켜짐(테스트·끄기) / 차단됨(설정에서 풀기) / 아이폰(홈 화면에 추가) / 지원 안 함.
 * 알림 권한은 '알림 받기'를 눌렀을 때만 물어봐요(한 번 거부하면 다시 물어볼 수 없어서 먼저 설명해요).
 */
export function PushOptIn({ className = '' }) {
  const { status, busy, run, test, note } = usePush();

  if (!status) return null;
  const box = `flex flex-col gap-2 rounded-lg border border-line bg-surface p-4 ${className}`;
  const help = blockedHelp(status);
  if (help) return <div className={box}>{help}</div>;

  if (status.subscribed) {
    return (
      <div className={box}>
        <Title icon={BellRing}>이 기기 알림이 켜져 있어요</Title>
        <div className="rounded-xl border border-line p-3"><PushPreviewSetting /></div>
        <p className="text-13 text-muted">처방의 복약 알림이 켜져 있으면 정해진 시간에 알림을 보내요. MY → 복약 알림에서 확인해 주세요.</p>
        <div className="flex flex-wrap gap-2">
          <SmallAction onClick={test} disabled={busy}>테스트 알림 보내기</SmallAction>
          <SmallAction onClick={() => run(disablePush, '이 기기의 알림을 껐어요.')} disabled={busy} muted>
            이 기기 알림 끄기
          </SmallAction>
        </div>
        {note}
      </div>
    );
  }

  return (
    <div className={box}>
      <Title icon={BellRing}>휴대폰으로 복약 알림 받기</Title>
      <p className="text-13 text-muted">
        사이트를 닫아 둬도 약 먹일 시간이 되면 휴대폰과 PC 알림창으로 알려 드려요. 다음 창에서 "허용"을 눌러 주세요.
      </p>
      <button
        type="button"
        onClick={() => run(enablePush, '알림을 켰어요. 테스트 알림으로 확인해 보세요.')}
        disabled={busy}
        className="inline-flex h-11 items-center justify-center rounded-lg bg-brand px-4 text-15 font-semibold text-on-brand hover:bg-brand-hover disabled:opacity-60"
      >
        {busy ? '켜는 중…' : '알림 받기'}
      </button>
      {note}
    </div>
  );
}

/**
 * 알림을 켤 수 없는 기기의 안내 { title, icon, body }(아이폰 홈 화면 추가, 지원 안 함, 차단). 켤 수 있으면 null이에요.
 * turnOn: 홈 화면에서 연 뒤 할 일, compact: 좁은 알림함용(설명을 줄여요)
 */
function blockedReason(status, { compact = false, turnOn = <><b className="font-semibold text-ink">알림 받기</b>를 눌러요</> } = {}) {
  // 아이폰·아이패드: 홈 화면에 추가한 앱에서만 웹 푸시가 돼요 (iOS 16.4 이상)
  if (status.support === 'ios-install') {
    return {
      title: '아이폰은 홈 화면에 추가해야 알림을 받을 수 있어요',
      icon: BellRing,
      body: (
        <>
          <ol className="flex list-decimal flex-col gap-1 pl-5 text-13 text-muted">
            <li>
              사파리 아래쪽 <Share size={14} className="inline align-[-2px]" aria-label="공유" /> 공유 버튼을 눌러요
            </li>
            <li>
              <SquarePlus size={14} className="inline align-[-2px]" aria-hidden /> <b className="font-semibold text-ink">홈 화면에 추가</b>를 눌러요
            </li>
            <li>홈 화면의 PillyMate로 열어서 {turnOn}</li>
          </ol>
          {!compact && <p className="text-12 text-muted">iOS 16.4 이상에서 돼요. 사파리 탭에서는 아이폰이 알림을 막아요.</p>}
        </>
      ),
    };
  }
  if (status.support === 'insecure' || status.support === 'unsupported') {
    return {
      title: '이 브라우저에서는 휴대폰 알림을 받을 수 없어요',
      icon: BellOff,
      body: (
        <p className="text-13 text-muted">
          {status.support === 'insecure'
            ? '보안 연결(https)로 연 PillyMate에서만 알림을 켤 수 있어요.'
            : '크롬·엣지·사파리 최신 버전에서 열어 주세요. 알림 대신 앱 안의 알림 목록은 그대로 볼 수 있어요.'}
        </p>
      ),
    };
  }
  if (status.permission === 'denied') {
    return {
      title: '알림이 차단돼 있어요',
      icon: BellOff,
      body: (
        <p className="text-13 text-muted">
          브라우저 주소창 왼쪽의 자물쇠(사이트 정보) → 알림 → <b className="font-semibold text-ink">허용</b>으로 바꾼 뒤 이 화면을 새로 고쳐 주세요.
          {!compact && ' 휴대폰은 설정 → 앱(브라우저) → 알림에서도 허용돼 있어야 해요.'}
        </p>
      ),
    };
  }
  return null;
}

/** 켤 수 없는 기기의 제목과 푸는 방법. 켤 수 있으면 null이에요. */
function blockedHelp(status, options) {
  const reason = blockedReason(status, options);
  return reason && (
    <>
      <Title icon={reason.icon} muted={reason.icon === BellOff}>{reason.title}</Title>
      {reason.body}
    </>
  );
}

const DEVICE_SWITCH = '휴대폰으로 복약 알림 받기';
const TURN_ON = <>MY의 <b className="font-semibold text-ink">{DEVICE_SWITCH}</b>를 켜요</>;

/** 한 번 거부하면 다시 물어볼 수 없어서, 켜기 전에 무엇을 눌러야 하는지 알려요. */
const needsAllow = (status) => !status.subscribed && status.permission !== 'granted';
const ALLOW_HINT = ' 켜면 나오는 다음 창에서 "허용"을 눌러 주세요.';

/** 알림함 맨 아래 카드 — 이 기기 알림을 스위치 하나로 켜고 꺼요. 켤 수 없는 기기는 스위치를 잠그고 푸는 방법을 보여요. */
export function PushSwitchCard({ className = '' }) {
  const { status, busy, run, note } = usePush();
  if (!status) return null;
  const blocked = blockedReason(status, { compact: true, turnOn: <><b className="font-semibold text-ink">{DEVICE_SWITCH}</b>를 켜요</> });
  const toggle = (on) =>
    on
      ? run(enablePush, '알림을 켰어요. MY의 복약 알림에서 테스트 알림을 보내 볼 수 있어요.')
      : run(disablePush, '이 기기의 알림을 껐어요.');
  return (
    <div className={`flex flex-col gap-2 rounded-lg border border-line p-3 ${className}`}>
      <div className="flex items-center gap-3">
        <BellRing size={18} strokeWidth={1.75} className="shrink-0 text-brand" aria-hidden />
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <p className="text-14 font-semibold">{DEVICE_SWITCH}</p>
          <p className="text-12 text-muted">
            {blocked?.title ?? (status.subscribed ? '이 기기 알림이 켜져 있어요.' : '사이트를 닫아 둬도 약 먹일 시간에 알려 드려요.')}
            {!blocked && needsAllow(status) && ALLOW_HINT}
          </p>
        </div>
        <Switch checked={status.subscribed} onChange={toggle} disabled={busy || (Boolean(blocked) && !status.subscribed)} aria-label={DEVICE_SWITCH} />
      </div>
      {blocked?.body}
      {note}
    </div>
  );
}

/** MY의 알림 카드 안 한 줄 — 이 기기 알림을 스위치로 켜고 꺼요. 켤 수 없는 기기는 아래에 방법을 보여요. */
export function PushSwitchRow() {
  const { status, busy, run, note } = usePush();
  const help = status && blockedHelp(status, { turnOn: TURN_ON });
  const toggle = (on) =>
    on
      ? run(enablePush, '알림을 켰어요. 아래 복약 알림에서 테스트 알림을 보내 볼 수 있어요.')
      : run(disablePush, '이 기기의 알림을 껐어요.');
  return (
    <div className="flex flex-col gap-3 px-4 py-3.5">
      <div className="flex items-start gap-3">
        <Bell size={20} strokeWidth={1.75} className="mt-0.5 shrink-0 text-brand" aria-hidden />
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <p className="text-15 font-semibold">{DEVICE_SWITCH}</p>
          <p className="text-13 text-muted">
            앱을 닫아도 복약 시간에 맞춰 알려드려요.
            {status && !help && needsAllow(status) && ALLOW_HINT}
          </p>
          {note}
        </div>
        <Switch
          checked={Boolean(status?.subscribed)}
          onChange={toggle}
          disabled={!status || busy || (Boolean(help) && !status.subscribed)}
          aria-label={DEVICE_SWITCH}
          className="self-center"
        />
      </div>
      {help && <div className="flex flex-col gap-2 rounded-lg border border-line p-3.5">{help}</div>}
    </div>
  );
}

/** '복약 알림' 화면의 '이 기기 알림' 카드 안 — 알림을 켠 기기에서만 미리보기를 고르고 테스트할 수 있어요. */
export function PushDeviceSettings() {
  const { status, busy, test, note } = usePush();
  if (!status) return <p role="status" className="px-4 py-3.5 text-14 text-muted">알림 상태를 확인하고 있어요.</p>;
  // 켤 수 없는 기기에는 MY에서 켜라고 하지 않고, 푸는 방법을 바로 보여요.
  const help = blockedHelp(status, { turnOn: TURN_ON });
  if (help) return <div className="flex flex-col gap-2 px-4 py-3.5">{help}</div>;
  if (!status.subscribed) {
    return <p className="px-4 py-3.5 text-14 text-muted">MY에서 ‘{DEVICE_SWITCH}’를 켜면 미리보기와 테스트를 할 수 있어요.</p>;
  }
  return (
    <div className="flex flex-col gap-2.5 px-4 py-3.5">
      <PushPreviewSetting />
      <p className="text-13 text-muted">처방의 복약 알림이 켜져 있으면 정해진 시간에 알림을 보내요.</p>
      <SmallAction onClick={test} disabled={busy}>테스트 알림 보내기</SmallAction>
      {note}
    </div>
  );
}

function Title({ icon: Icon, muted, children }) {
  return (
    <p className="flex items-center gap-2 text-14 font-semibold text-ink">
      <Icon size={18} strokeWidth={1.75} className={`shrink-0 ${muted ? 'text-faint' : 'text-brand'}`} aria-hidden />
      {children}
    </p>
  );
}

function SmallAction({ muted, children, ...props }) {
  return (
    <button
      type="button"
      className={`inline-flex min-h-11 items-center self-start rounded-md border border-line px-3 text-13 font-semibold hover:bg-paper disabled:opacity-60 ${muted ? 'text-muted' : 'text-brand'}`}
      {...props}
    >
      {children}
    </button>
  );
}

// 알림에 보일 내용. value는 sw.js가 읽는 값이에요. 한 번도 고르지 않았으면 이름만 보여요.
const PREVIEWS = [
  { value: 'name', label: '이름만', example: '💊 가온 저녁 약 먹일 시간이에요' },
  { value: 'true', label: '이름과 약', example: '💊 가온 저녁 약 먹일 시간이에요 (감기시럽 5mL)' },
  { value: 'false', label: '모두 숨기기', example: '💊 약 챙길 시간이에요' },
];
const PREVIEW_CACHE = 'pillymate-notification-settings';
const PREVIEW_KEY = '/notification-preview-setting';

function PushPreviewSetting() {
  const [value, setValue] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    caches.open(PREVIEW_CACHE)
      .then((cache) => cache.match(PREVIEW_KEY))
      .then((response) => response?.text())
      .then((saved) => setValue(PREVIEWS.some((p) => p.value === saved) ? saved : 'name'))
      .catch(() => setValue('false'));
  }, []);

  async function choose(next) {
    if (next === value) return;
    setError('');
    try {
      const cache = await caches.open(PREVIEW_CACHE);
      await cache.put(PREVIEW_KEY, new Response(next));
      setValue(next);
    } catch {
      setError('설정을 저장하지 못했어요.');
    }
  }

  const picked = PREVIEWS.find((p) => p.value === value);
  return (
    <div className="flex flex-col gap-2">
      <p className="text-14 font-semibold text-ink">알림에 보일 내용</p>
      <Segmented label="알림에 보일 내용" options={PREVIEWS} value={value} onChange={choose} />
      {picked && (
        <div className="flex flex-col gap-1 rounded-lg bg-quiet p-3">
          <p className="text-13 text-ink">예시: {picked.example}</p>
          <p className="text-12 text-muted">
            {value === 'false' ? '누구의 약인지는 알림을 눌러야 알 수 있어요.' : '잠금 화면에도 아이 이름이 보여요.'}
          </p>
        </div>
      )}
      {error && <p role="alert" className="text-13 text-danger">{error}</p>}
    </div>
  );
}
