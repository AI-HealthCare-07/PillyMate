import { startTransition, useCallback, useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { handleUnauthorized, hasValidToken, readToken } from '../../api/authSession.js';
import { decidePushMove, finishPushTarget, heldPushTarget, subscribePushTarget, takePushTarget } from '../../state/pushTarget.js';
import { useRecords } from '../../state/records.jsx';
import { useSelectedChild } from '../../state/selectedChild.jsx';
import { leavingLabels, unsavedLabels } from '../../state/unsaved.js';
import { DoseOverlapDialog } from '../home/DoseOverlapDialog.jsx';
import { AlertDialog } from './AlertDialog.jsx';
import { Button } from './Button.jsx';
import { DialogActions } from './DialogActions.jsx';
import { useDialog } from './useDialog.js';

const LOGIN = '/login';
const HOME = '/home';
const CONFIRM = '/prescriptions/confirm';
const HISTORY = '/history';
const CHECK_LIMIT_MS = 10_000;
const ignore = () => {};

/**
 * 복약 푸시를 누르면 그 약을 먹일 아이의 홈을, 투약확인서 푸시를 누르면 그 아이의 어린이집 기록을 열어요. 앱에 한 번만 둬요.
 * 푸시의 번호만 믿지 않고, 아이 목록을 새로 받아 내 아이인지 확인한 뒤 옮겨요. 확실하지 않으면 다른 아이를 보이지 않고 알려요.
 * 확인하는 동안에는 화면을 덮어요. 보던 아이의 약에 '먹였어요'를 누르는 일을 막아요.
 */
export function PushChildOpener({ go }) {
  const { pathname, search } = useLocation();
  const { childList, childId, loadLatestChildren, selectChild } = useSelectedChild();
  const { dropOverlaps } = useRecords();
  const signedIn = hasValidToken();
  // 새 창으로 열렸으면 main.jsx가 번호를 먼저 꺼내 둬서, 첫 화면부터 덮어요.
  const [checking, setChecking] = useState(() => signedIn && Boolean(heldPushTarget()));
  const [notice, setNotice] = useState(null); // { kind: 'ask' | 'missing' | 'failed' | 'login', target, name, labels }
  const now = useRef(null);
  now.current = { pathname, search, childId, childList };
  const order = useRef(0); // 누를 때마다 커져요. 앞 순번의 늦은 응답은 버려요.
  const handling = useRef(null); // 지금 다루는 번호의 at

  const finish = useCallback(() => {
    order.current += 1;
    finishPushTarget(handling.current);
    handling.current = null;
    setChecking(false);
    setNotice(null);
  }, []);

  const move = useCallback(({ childId: id, view }) => {
    // 아이와 화면을 한 번에 바꿔요. 기록과 가이드 화면은 아이가 바뀌면 주소를 고쳐서, 아이만 먼저 바뀌면 홈으로 가지 못해요.
    startTransition(() => {
      dropOverlaps(); // 보던 아이의 복약 체크를 묻는 창이 옮긴 아이의 홈 위에 뜨지 않게 해요.
      selectChild(id);
      // 확인 화면은 약을 고치는 동안 방문 기록을 하나 더 넣어 둬서, 그 자리를 홈으로 바꿔요. 이미 홈이면 기록을 늘리지 않아요.
      const daycare = view === 'daycare';
      go(daycare ? 'daycare' : 'home', undefined, { replace: [CONFIRM, daycare ? HISTORY : HOME].includes(now.current.pathname) });
      finish();
    });
  }, [dropOverlaps, selectChild, go, finish]);
  const moveRef = useRef(move);
  moveRef.current = move;

  /** 로그인이 만료된 채 열려 있던 화면이면 로그인 화면으로 보내요. 번호는 이 탭에 남아서 로그인하면 이어서 해요. */
  const askLogin = useCallback(() => {
    if (now.current.pathname === LOGIN) return;
    const labels = unsavedLabels(); // 앱을 새로 불러와서 골라 둔 사진처럼 옮겨도 남던 값까지 사라져요.
    // 토큰이 없으면 이미 로그인 화면으로 가는 중이라 덮어 둬요.
    if (labels.length && readToken()) {
      setChecking(false);
      setNotice({ kind: 'login', labels });
    } else handleUnauthorized();
  }, []);

  const open = useCallback(async (target) => {
    if (!hasValidToken()) {
      askLogin();
      return;
    }
    const turn = (order.current += 1);
    handling.current = target.at;
    setNotice(null);
    setChecking(true);
    let timer;
    const list = await Promise.race([
      loadLatestChildren(),
      new Promise((resolve) => { timer = setTimeout(resolve, CHECK_LIMIT_MS, null); }),
    ]);
    clearTimeout(timer);
    if (turn !== order.current) return;
    const child = list?.find((c) => c.id === target.childId);
    const labels = leavingLabels();
    const next = decidePushMove({
      signedIn: hasValidToken(),
      refresh: list ? 'fresh' : 'failed',
      inList: Boolean(child),
      samePlace: now.current.childId === target.childId && (target.view === 'daycare'
        ? now.current.pathname === HISTORY && new URLSearchParams(now.current.search).get('tab') === 'daycare'
        : now.current.pathname === HOME),
      labels,
    });
    if (next === 'move') moveRef.current(target);
    else if (next === 'stay') finish();
    else if (next === 'wait') askLogin(); // 확인하는 사이 로그인이 풀렸어요. 새로 불러올 때까지 덮어 둬요.
    else {
      setChecking(false);
      setNotice({ kind: next, target, name: child?.name, labels, others: list?.length > 0 });
    }
  }, [loadLatestChildren, finish, askLogin]);

  // 앱을 열 때, 로그인했을 때, 메시지가 왔을 때, 화면이 다시 보일 때 확인해요.
  useEffect(() => {
    if (!signedIn) {
      handling.current = null;
      setChecking(false);
      return subscribePushTarget(open); // 만료된 뒤 다시 그려진 화면에서도 푸시를 받아야 로그인 화면으로 보낼 수 있어요.
    }
    const check = async () => {
      // 이 탭에 번호가 있으면 저장소를 기다리지 않고 바로 열어요. 저장소가 답하지 않으면 덮개가 걷히지 않아요.
      const held = heldPushTarget();
      if (held && held.at !== handling.current) open(held);
      const target = await takePushTarget();
      if (target && target.at !== handling.current && !(held && target.at <= held.at)) open(target);
      else if (!target && handling.current === null) setChecking(false);
    };
    const onVisible = () => { if (document.visibilityState === 'visible') check(); };
    check();
    const stop = subscribePushTarget(open);
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      stop();
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [signedIn, open]);

  const confirmMove = () => {
    // 물어보는 사이 공유가 해제됐으면 옮기지 않아요.
    if (childList.some((c) => c.id === notice.target.childId)) move(notice.target);
    else setNotice({ ...notice, kind: 'missing', others: childList.length > 0 });
  };

  const coverRef = useRef(null);
  useDialog(checking, ignore, coverRef);

  const { kind, name, labels = [], others } = notice ?? {};
  return (
    <>
      {/* 덮개나 안내 뒤에 가려진 채 열리면 보이지 않는 '그래도 체크하기'가 Enter로 눌려요. 끝난 뒤에 보여요. */}
      <DoseOverlapDialog paused={checking || Boolean(notice)} />
      {checking && (
        <div ref={coverRef} tabIndex={-1} data-autofocus className="fixed inset-0 z-[60] flex items-center justify-center bg-paper p-6 outline-none">
          <p role="status" className="text-16 font-semibold text-muted">알림의 아이를 확인하고 있어요.</p>
        </div>
      )}
      <AlertDialog
        open={kind === 'ask'}
        onClose={finish}
        title={<span className="break-words">{name}의 {notice?.target?.view === 'daycare' ? '어린이집 기록' : '홈'}으로 옮길까요?</span>}
        description="옮기면 아래 내용이 사라져요."
      >
        <ul className="flex list-inside list-disc flex-col gap-1 rounded-xl bg-paper px-4 py-3 text-14">
          {labels.map((label) => <li key={label}>{label}</li>)}
        </ul>
        <DialogActions>
          <Button className="w-full" onClick={confirmMove}>옮기기</Button>
          <Button variant="secondary" className="w-full" data-autofocus onClick={finish}>계속 작성하기</Button>
        </DialogActions>
      </AlertDialog>
      <AlertDialog
        open={kind === 'login'}
        onClose={finish}
        title="로그인이 만료됐어요"
        description="로그인 화면으로 가면 아래 내용이 사라져요. 필요하면 먼저 옮겨 적어 주세요."
      >
        <ul className="flex list-inside list-disc flex-col gap-1 rounded-xl bg-paper px-4 py-3 text-14">
          {labels.map((label) => <li key={label}>{label}</li>)}
        </ul>
        <DialogActions>
          <Button className="w-full" onClick={handleUnauthorized}>로그인하기</Button>
          <Button variant="secondary" className="w-full" data-autofocus onClick={finish}>이 화면에 있기</Button>
        </DialogActions>
      </AlertDialog>
      <AlertDialog
        open={kind === 'missing'}
        onClose={finish}
        title="이 알림의 아이를 볼 수 없어요"
        description={`삭제됐거나 공유가 해제된 아이일 수 있어요.${others ? ' 지금 화면은 다른 아이의 정보예요.' : ''}`}
      >
        <DialogActions>
          <Button className="w-full" onClick={finish}>확인</Button>
        </DialogActions>
      </AlertDialog>
      <AlertDialog
        open={kind === 'failed'}
        onClose={finish}
        title="알림의 아이를 불러오지 못했어요"
        description="지금 화면은 다른 아이의 정보일 수 있어요. 인터넷 연결을 확인해 주세요."
      >
        <DialogActions>
          <Button className="w-full" onClick={() => open(notice.target)}>다시 시도</Button>
          <Button variant="secondary" className="w-full" onClick={finish}>닫기</Button>
        </DialogActions>
      </AlertDialog>
    </>
  );
}
