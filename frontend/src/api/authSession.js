/**
 * 로그인 정보(토큰) 한곳 관리 — 토큰 읽기, 만료 확인, 보호자 번호, 로그아웃·401 처리.
 * 토큰은 브라우저 단위(localStorage)로 둬요. 앱이나 탭을 닫았다 열어도 토큰 유효시간(12시간)까지 로그인이 유지돼요.
 * 탭끼리 같은 토큰을 쓰므로, 다른 탭에서 로그아웃하거나 계정을 바꾸면 이 탭도 새로 불러와요(watchAccountChange).
 *
 * 로그아웃·인증 실패 때는 화면 메모리(아이 목록, 기록, 처방 올리기 임시 데이터, 챗봇 대화 등)가 다음 사람에게
 * 남지 않도록 페이지를 새로 불러와요(location.replace). 브라우저 저장소에는 의료 정보를 두지 않아서,
 * 새로 불러오면 이전 계정의 화면 값이 모두 사라져요.
 */
import { clearPushTarget } from '../state/pushTarget.js';

export const TOKEN_KEY = 'access_token';
const LOGIN_PATH = '/login';

function storedToken() {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

/** 이 화면이 서버에 보낼 토큰. 다른 탭에서 계정이 바뀌었으면 null — 이전 계정 화면의 요청이 새 계정 토큰으로 나가지 않게 해요. */
export function readToken() {
  const token = storedToken();
  return isOtherAccount(token) ? null : token;
}

/** 로그인 성공 — 받은 토큰을 저장해요. 저장이 막힌 브라우저면 오류를 그대로 던져서 로그인 화면이 알려 줘요. */
export function saveToken(token) {
  localStorage.setItem(TOKEN_KEY, token);
  setPageAccount(token);
}

/** JWT 본문. 형식이 아니면 null — 서명 검증은 서버가 해요. 여기서는 만료 시각과 보호자 번호만 봐요. */
function payloadOf(token) {
  try {
    const part = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    return JSON.parse(atob(part.padEnd(part.length + ((4 - (part.length % 4)) % 4), '=')));
  } catch {
    return null;
  }
}

/** 토큰이 있고 만료되지 않았는지. 만료 시각(exp)이 없는 토큰은 서버 판단에 맡겨요. */
export function hasValidToken(token = storedToken()) {
  if (!token) return false;
  const exp = payloadOf(token)?.exp;
  return !(typeof exp === 'number' && exp * 1000 <= Date.now());
}

/** 로그인한 보호자 번호(토큰의 guardian_id). 계정마다 '마지막으로 고른 아이'를 따로 기억할 때 써요. */
export function guardianIdOf(token = storedToken()) {
  const id = token ? payloadOf(token)?.guardian_id : null;
  return id === undefined || id === null ? null : String(id);
}

export function clearToken() {
  try {
    localStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(TOKEN_KEY); // 예전 버전이 탭에 남긴 토큰
    // 이 탭에 남긴 화면 보조 값(알림을 켠 시각)도 계정이 바뀌면 의미가 없어서 함께 지워요.
    sessionStorage.removeItem('pillymate.alarmSince');
  } catch {
    // 저장소가 막힌 브라우저 — 지울 것이 없어요.
  }
}

// 이 화면이 쓰는 계정과 토큰. 로그인하기 전에 연 탭은 앱 화면으로 넘어올 때 정해요(watchAccountChange).
let pageGuardianId = null;
let pageToken = null;
function setPageAccount(token) {
  pageToken = token;
  pageGuardianId = guardianIdOf(token);
}
setPageAccount(storedToken());

function isOtherAccount(token) {
  return Boolean(pageGuardianId && token) && guardianIdOf(token) !== pageGuardianId;
}
let accountChanged = false;

/** 다른 탭에서 계정이 바뀌어 새로 불러오는 중인지 — 이때는 '작성 중인 값' 확인창으로 막지 않아요(RefreshGuard). */
export const isAccountChanged = () => accountChanged;

/**
 * 다른 탭에서 로그아웃하거나 다른 계정으로 로그인하면 이 탭도 새로 불러와요.
 * 그대로 두면 이전 계정의 아이·처방이 화면에 남고, 여기서 저장한 값이 새 계정의 토큰으로 나가요.
 * 멈춰 있던 탭은 storage 이벤트를 놓칠 수 있어서, 화면이 다시 보일 때도 확인해요. 같은 계정으로 다시 로그인한 것은 그대로 둬요.
 */
export function watchAccountChange(onChange) {
  const check = () => {
    const token = storedToken();
    // 만료로 토큰을 지우고 로그인 화면에 가는 중이에요. 계정이 바뀐 것으로 보면, 로그인한 뒤 열 알림의 번호까지 지워요.
    // 뒤로가기로 되살아난 화면에는 새 토큰이 있을 수 있어서, 토큰이 없을 때만 건너뛰어요.
    if (redirecting && !token) return;
    if (!pageGuardianId) setPageAccount(token);
    if (accountChanged || !pageGuardianId || guardianIdOf(token) === pageGuardianId) return;
    accountChanged = true;
    try {
      sessionStorage.removeItem('pillymate.alarmSince');
    } catch {
      // 저장소가 막힌 브라우저 — 지울 것이 없어요.
    }
    clearPushTarget(); // 이전 계정이 누른 알림이 새 계정 화면에서 이어지지 않게
    onChange();
  };
  check();
  window.addEventListener('storage', check);
  window.addEventListener('pageshow', check);
  document.addEventListener('visibilitychange', check);
  return () => {
    window.removeEventListener('storage', check);
    window.removeEventListener('pageshow', check);
    document.removeEventListener('visibilitychange', check);
  };
}

/** 로그인 화면으로 새로 불러가요. 방문 기록을 바꿔치기해서 뒤로가기로 이전 화면 메모리를 다시 보지 않게 해요. */
function reloadToLogin(reason) {
  window.location.replace(reason ? `${LOGIN_PATH}?reason=${reason}` : LOGIN_PATH);
}

/**
 * 이 기기의 복약 알림(웹 푸시) 구독을 지워요. 로그아웃한 기기에 아이 이름이 담긴 알림이 계속 오지 않게요.
 * 알림 모듈은 필요할 때만 불러오고, 2초 안에 끝나지 않으면 기다리지 않아요(로그아웃이 막히지 않게).
 */
async function releasePushQuietly(options) {
  try {
    const { releasePush } = await import('./webPush.js');
    await Promise.race([releasePush(options), new Promise((resolve) => setTimeout(resolve, 2000))]);
  } catch {
    // 알림을 지원하지 않는 브라우저이거나 이미 해제됨 — 로그아웃은 그대로 해요.
  }
}

/**
 * 부보호자 초대 링크로 들어왔다가 저장해 둔 토큰(childShares.js의 PENDING_INVITE_KEY)을 지워요.
 * 직접 로그아웃·탈퇴할 때만 지워요. 로그인 만료(clearToken)에서는 남겨야 다시 로그인한 뒤 초대 화면으로 돌아가요.
 * (childShares.js가 이 파일을 불러서, 순환을 피하려고 키 문자열을 여기에 적어요.)
 */
function clearPendingInviteQuietly() {
  try {
    sessionStorage.removeItem('pillymate.pendingInvite');
  } catch {
    // 저장소가 막힌 브라우저 — 지울 것이 없어요.
  }
}

/** 누른 알림의 아이 번호를 지워요. 다음에 로그인한 사람의 화면이 바뀌지 않게요. 로그아웃이 막히지 않게 2초만 기다려요. */
const clearPushTargetQuietly = () =>
  Promise.race([clearPushTarget(), new Promise((resolve) => setTimeout(resolve, 2000))]);

/** 로그아웃 — 이 기기의 알림 구독을 지우고, 토큰을 지운 뒤 앱을 새로 불러와 이 탭의 모든 화면 값을 비워요. */
export async function signOut() {
  await Promise.all([releasePushQuietly({ server: true }), clearPushTargetQuietly()]);
  // 같은 탭에서 다른 계정으로 로그인했을 때 예전 초대 화면으로 가지 않게 (#130 리뷰)
  clearPendingInviteQuietly();
  clearToken();
  reloadToLogin();
}

/**
 * 회원 탈퇴 뒤 — 이 브라우저에 남긴 이 계정의 값(마지막으로 고른 아이)과 토큰을 지우고,
 * 앱을 새로 불러와 로그인 화면에서 탈퇴 완료를 알려요. 서버의 기록은 이미 모두 지워졌어요.
 */
export async function finishWithdrawal() {
  // 서버의 알림 구독은 탈퇴와 함께 지워졌어요. 브라우저 쪽 구독만 해제해요.
  await Promise.all([releasePushQuietly({ server: false }), clearPushTargetQuietly()]);
  const guardianId = guardianIdOf();
  try {
    if (guardianId) {
      localStorage.removeItem(`pillymate.selectedChildId.${guardianId}`);
      sessionStorage.removeItem(`pillymate.selectedChildId.${guardianId}`);
    }
    localStorage.removeItem('pillymate.selectedChildId');
  } catch {
    // 저장소가 막힌 브라우저 — 지울 것이 없어요.
  }
  clearPendingInviteQuietly();
  clearToken();
  reloadToLogin('withdrawn');
}

/**
 * 서버가 401(로그인 만료·잘못된 토큰)을 돌려줬을 때 API 모듈이 불러요.
 * 같은 순간 여러 요청이 401이어도 한 번만 이동해요.
 */
let redirecting = false;
export function handleUnauthorized() {
  if (redirecting) return;
  redirecting = true;
  // 다른 탭에서 새로 로그인했으면 이전 토큰의 401이에요. 새 로그인은 지우지 않고 화면만 새로 불러와요.
  const token = storedToken();
  if (token && token !== pageToken && hasValidToken(token)) {
    accountChanged = true;
    window.location.replace('/');
    return;
  }
  clearToken();
  reloadToLogin('expired');
}
