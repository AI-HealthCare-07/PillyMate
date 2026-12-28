import { TemporarySharePublic } from './screens/temporaryShare.jsx';
import { TEMPORARY_SHARE_PAGE_PATH } from './api/temporaryShares.js';
import { InviteScreen, ShareScreen } from './screens/share.jsx';
import { INVITE_PAGE_PATH } from './api/childShares.js';
import { ChatProvider } from './state/chat.jsx';
import { useCallback, useEffect, useLayoutEffect } from 'react';
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import { hasValidToken, readToken, guardianIdOf, watchAccountChange } from './api/authSession.js';
import { syncPushSubscription } from './api/webPush.js';
import { LoginScreen } from './screens/auth.jsx';
import { ChildAddScreen, ChildEditScreen } from './screens/children.jsx';
import { ReadingScreen, UploadScreen } from './screens/upload.jsx';
import { ConfirmScreen } from './screens/confirm.jsx';
import { clearRetakeCarry, getPrescriptionDraft } from './screens/fe2Draft.js';
import { PrescriptionConsentGate } from './components/child/ConsentRequired.jsx';
import { GuideErrorScreen, GuideLoadingScreen, GuideScreen } from './screens/guide.jsx';
import { HistoryScreen } from './screens/history.jsx';
import { ChatScreen } from './screens/chat.jsx';
import { HomeScreen } from './screens/home.jsx';
import { MyScreen } from './screens/my.jsx';
import { MyAlarmsScreen } from './screens/myAlarms.jsx';
import { MyPrivacyScreen } from './screens/myPrivacy.jsx';
import { WithdrawScreen } from './screens/withdraw.jsx';
import {
  MedicationRequestResultScreen, MedicationRequestScreen, MedicationRequestSentScreen, MedicationRequestTeacherScreen,
} from './screens/medicationRequest.jsx';
import { SHARE_PAGE_PATH } from './api/medicationRequests.js';
import { CHILD_CONSENT_PAGE_PATH } from './api/childConsents.js';
import { ChildConsentScreen } from './screens/childConsent.jsx';
import { SelectedChildProvider } from './state/selectedChild.jsx';
import { RecordsProvider } from './state/records.jsx';
import { RefreshGuard } from './components/ui/RefreshGuard.jsx';
import { PushChildOpener } from './components/ui/PushChildOpener.jsx';

/**
 * 화면 키 → 주소. 화면 컴포넌트는 go('confirm')처럼 키로 이동하고,
 * 실제 주소는 여기 한 곳에서만 관리해요. 넘길 값이 있으면 go('child-edit', { childId })처럼 둘째 인자로 줘요.
 * 잠깐 거쳐 가는 화면(읽는 중, 만드는 중)에서 넘어갈 때는 go(key, undefined, { replace: true })로
 * 방문 기록을 바꿔치기해서, 뒤로가기를 눌렀을 때 그 화면으로 다시 돌아가지 않게 해요.
 */

/** 동의가 빠진 아이의 '확인 전' 처방은 확정 화면 대신 필요한 동의를 안내해요. */
function GatedConfirmScreen(props) {
  const { state } = useLocation();
  const prescriptionId = state?.prescriptionId ?? getPrescriptionDraft()?.prescriptionId;
  return (
    <PrescriptionConsentGate prescriptionId={prescriptionId} {...props}>
      <ConfirmScreen {...props} />
    </PrescriptionConsentGate>
  );
}

export const ROUTES = {
  login: { path: '/login', Screen: LoginScreen },
  home: { path: '/home', Screen: HomeScreen },
  my: { path: '/my', Screen: MyScreen },
  'my-alarms': { path: '/my/alarms', Screen: MyAlarmsScreen },
  'my-privacy': { path: '/my/privacy', Screen: MyPrivacyScreen },
  share: { path: '/share', Screen: ShareScreen },
  // 예전 아이 목록 주소 — 아이 관리는 MY에서 해요.
  children: { path: '/children', Screen: () => <Navigate to="/my" replace /> },
  'child-add': { path: '/children/new', Screen: ChildAddScreen },
  'child-edit': { path: '/children/edit', Screen: ChildEditScreen },
  upload: { path: '/upload', Screen: UploadScreen },
  reading: { path: '/upload/reading', Screen: ReadingScreen },
  confirm: { path: '/prescriptions/confirm', Screen: GatedConfirmScreen },
  'guide-loading': { path: '/guide/loading', Screen: GuideLoadingScreen },
  guide: { path: '/guide', Screen: GuideScreen },
  'guide-error': { path: '/guide/error', Screen: GuideErrorScreen },
  history: { path: '/history', Screen: HistoryScreen },
  guides: { path: '/guides', Screen: () => <Navigate to="/history?tab=guides" replace /> },
  // 투약확인서 푸시가 여는 주소
  daycare: { path: '/daycare', Screen: () => <Navigate to="/history?tab=daycare" replace /> },
  chat: { path: '/chat', Screen: ChatScreen },
  withdraw: { path: '/account/withdraw', Screen: WithdrawScreen },
  'medication-request': { path: '/medication-request', Screen: MedicationRequestScreen },
  'medication-request-sent': { path: '/medication-request/sent', Screen: MedicationRequestSentScreen },
  'medication-request-result': { path: '/medication-request/result', Screen: MedicationRequestResultScreen },
};

/**
 * 로그인해야 볼 수 있는 화면의 문 — 토큰이 없거나 만료됐으면 로그인 화면으로 바꿔치기해요(뒤로가기로 돌아오지 않게).
 * 만료된 토큰은 로그인 화면이 지워요. 새 탭·새로고침에서도 '아이를 등록해 주세요'로 잘못 보이지 않아요.
 */
function RequireAuth({ children }) {
  const location = useLocation();
  if (hasValidToken()) return children;
  // 만료된 토큰은 로그인 화면에서 지워요(렌더 중에 지우면 StrictMode 두 번째 렌더에서 '만료' 이유를 잃어요).
  const expired = Boolean(readToken());
  return <Navigate to={expired ? '/login?reason=expired' : '/login'} replace state={{ from: location.pathname }} />;
}

/** 로그인한 상태로 로그인 화면에 오면(뒤로가기·주소 입력) 홈으로 보내요. */
function GuestOnly({ children }) {
  return hasValidToken() ? <Navigate to={ROUTES.home.path} replace /> : children;
}

/**
 * 로그아웃한 뒤 브라우저 뒤로가기로 '페이지 통째 캐시(bfcache)'가 되살아나면 이전 화면 메모리가 보일 수 있어요.
 * 그렇게 되살아났는데 로그인 정보가 없으면 새로 불러와 로그인 화면으로 가요.
 */
function useReloadRestoredPageWhenSignedOut() {
  useEffect(() => {
    const onShow = (e) => {
      if (e.persisted && !hasValidToken()) window.location.replace('/login');
    };
    window.addEventListener('pageshow', onShow);
    return () => window.removeEventListener('pageshow', onShow);
  }, []);
}

/**
 * 다른 탭에서 로그아웃하거나 계정을 바꾸면 이 탭도 새로 불러와요(authSession.js).
 * 로그인 없이 여는 공유·동의 화면과 로그인 화면은 계정 정보를 보여 주지 않아서 그대로 둬요.
 */
function useReloadOnAccountChange(pathname) {
  const ignored = [ROUTES.login.path, TEMPORARY_SHARE_PAGE_PATH, SHARE_PAGE_PATH, CHILD_CONSENT_PAGE_PATH].includes(pathname);
  useEffect(() => {
    if (ignored) return undefined;
    return watchAccountChange(() => {
      // 초대 화면은 초대를 이어서 받을 수 있게 그 자리에서, 나머지는 이전 계정의 이동 값이 남지 않게 처음 화면부터 열어요.
      if (window.location.pathname === INVITE_PAGE_PATH) window.location.reload();
      else window.location.replace('/');
    });
  }, [ignored]);
}

/**
 * 로그인한 계정이 바뀔 때마다, 이 기기에 알림 구독이 있으면 지금 계정으로 서버에 다시 알려요.
 * 같은 기기에서 계정이 바뀌었거나 서버 기록이 사라졌어도 알림이 맞는 사람에게 가요. 새로 구독하지는 않아요.
 */
function useSyncPushSubscription(guardianId) {
  useEffect(() => {
    if (guardianId && hasValidToken()) syncPushSubscription();
  }, [guardianId]);
}

/**
 * 화면(주소의 경로)이 바뀌면 맨 위에서 시작해요. 문서가 스크롤되는 화면은 스크롤 위치가 다음 화면에도 남아서 필요해요.
 * go()를 거치지 않고 navigate()를 바로 부르는 곳과 뒤로가기도 같이 걸려요. ?tab=처럼 검색 값만 바뀌면 그대로 둬요.
 */
function useScrollTopOnPathChange(pathname) {
  useEffect(() => {
    window.history.scrollRestoration = 'manual';
  }, []);
  useLayoutEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
}

/** 다시 찍기로 이어 줄 값은 처방 올리기 → 읽는 중 → 확인을 벗어나면 지워요(다음 처방에 섞이지 않게). */
const RETAKE_PATHS = [ROUTES.upload.path, ROUTES.reading.path, ROUTES.confirm.path];
function useForgetRetakeCarry(pathname) {
  useEffect(() => {
    if (!RETAKE_PATHS.includes(pathname)) clearRetakeCarry();
  }, [pathname]);
}

export default function App() {
  useReloadRestoredPageWhenSignedOut();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  useReloadOnAccountChange(pathname);
  useScrollTopOnPathChange(pathname);
  useForgetRetakeCarry(pathname);
  const chatSession = pathname === '/login'
    ? 'logged-out'
    : guardianIdOf() || 'anonymous';
  useSyncPushSubscription(pathname === '/login' ? null : guardianIdOf());
  const go = useCallback(
    (key, state, { replace = false } = {}) => {
      navigate(ROUTES[key]?.path ?? '/', { state, replace });
      window.scrollTo(0, 0);
      // 화면 본문은 앱 틀의 스크롤 영역에서 움직여요. 같은 틀을 쓰는 화면으로 가도 맨 위에서 시작해요.
      document.querySelector('[data-app-scroll]')?.scrollTo(0, 0);
    },
    [navigate],
  );
  // 뒤로가기 — 앱 안에서 온 이전 화면이 있으면 그리로, 주소로 바로 들어온 경우엔 fallback 화면으로 가요.
  const back = useCallback(
    (fallback = 'home') => {
      if ((window.history.state?.idx ?? 0) > 0) navigate(-1);
      else go(fallback, undefined, { replace: true });
    },
    [navigate, go],
  );
  // 교사용 투약확인서 — 공유 링크로 로그인 없이 열어요(그 의뢰서 하나만).
  // 아이 목록·처방 기록을 받는 Provider 밖에서 그려요. 안에 두면 로그인하지 않은 교사의 목록 요청이 401이 되어 로그인 화면으로 가요.
  // 링크는 /share/medication-request#토큰 — 토큰은 화면이 location.hash로 읽어요.
  if (pathname === TEMPORARY_SHARE_PAGE_PATH) {
    return (
      <Routes>
        <Route
          path={TEMPORARY_SHARE_PAGE_PATH}
          element={<TemporarySharePublic />}
        />
      </Routes>
    );
  }

  if (pathname === SHARE_PAGE_PATH) {
    return (
      <Routes>
        <Route path={SHARE_PAGE_PATH} element={<MedicationRequestTeacherScreen />} />
      </Routes>
    );
  }
  // 만 14세 이상 아이 본인 동의 — 보호자가 만든 1회용 링크로 로그인 없이 열어요(교사용 화면과 같은 이유로 Provider 밖).
  // 링크는 /child-consent#토큰. 보호자가 로그인한 같은 기기에서 열어도 보호자 정보는 쓰지 않아요.
  if (pathname === CHILD_CONSENT_PAGE_PATH) {
    return (
      <Routes>
        <Route path={CHILD_CONSENT_PAGE_PATH} element={<ChildConsentScreen />} />
      </Routes>
    );
  }
  // 부보호자 초대 수락 — /invite#토큰. 로그인 전에도 열리므로 아이 목록 Provider 밖에서 그려요(교사용 화면과 같은 이유).
  // 로그인이 필요하면 화면이 토큰을 이 탭에 저장해 두고 로그인 화면으로 보내고, 로그인 뒤 이 화면으로 돌아와요.
  if (pathname === INVITE_PAGE_PATH) {
    return (
      <Routes>
        <Route path={INVITE_PAGE_PATH} element={<InviteScreen />} />
      </Routes>
    );
  }
  return (
    <SelectedChildProvider>
      <RecordsProvider>
      <ChatProvider key={chatSession}>
      <Routes>
        {Object.entries(ROUTES).map(([key, { path, Screen }]) => (
          <Route
            key={key}
            path={path}
            element={
              key === 'login' ? (
                <GuestOnly><Screen go={go} back={back} onTab={go} /></GuestOnly>
              ) : (
                <RequireAuth><Screen go={go} back={back} onTab={go} /></RequireAuth>
              )
            }
          />
        ))}
        <Route path="*" element={<Navigate to={ROUTES.login.path} replace />} />
      </Routes>
      <RefreshGuard />
      <PushChildOpener go={go} />
      </ChatProvider>
      </RecordsProvider>
    </SelectedChildProvider>
  );
}
