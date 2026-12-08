/**
 * 웹 푸시 구독 — 사이트를 닫아 둬도 복약 시간에 휴대폰·PC 알림창으로 알림이 오게 해요.
 *
 * 흐름: 서비스 워커(/sw.js) 등록 → 알림 권한 요청 → 서버 공개 키(VAPID)로 구독 → POST /push/subscriptions
 * 보내는 쪽은 서버의 push-scheduler가 매분 맡아요(app/services/push_scheduler.py).
 *
 * - 알림 권한은 버튼을 눌렀을 때만 물어봐요. 한 번 거부하면 코드로 다시 물어볼 수 없어서 브라우저 설정에서 풀어야 해요.
 * - iPhone·iPad(iOS 16.4+)는 홈 화면에 추가한 PillyMate에서만 웹 푸시가 돼요. 사파리 탭에서는 안내만 보여요.
 * - 로그아웃하면 이 기기의 구독을 서버와 브라우저에서 모두 지워요(같은 기기를 다른 사람이 써도 알림이 잘못 가지 않게).
 *   로그인 시간(토큰 12시간)이 지나기만 한 경우에는 지우지 않아요. 알림은 로그인과 상관없이 계속 와요.
 */
import { handleUnauthorized, readToken } from './authSession.js';

export const SW_URL = '/sw.js';

export class PushApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'PushApiError';
    this.status = status;
  }
}

async function request(path, { method = 'GET', body, fallback = '알림 설정을 처리하지 못했어요.' } = {}) {
  const token = readToken();
  let response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      headers: { ...(body ? { 'Content-Type': 'application/json' } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new PushApiError('서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.');
  }
  if (response.status === 401) handleUnauthorized();
  const data = await response.json().catch(() => null);
  if (response.ok) return data;
  const message = typeof data?.detail === 'string' ? data.detail : fallback;
  throw new PushApiError(message, response.status);
}

// ------------------------------------------------------------------ 기기·브라우저 확인

/** iPhone·iPad (iPadOS는 맥처럼 보여서 터치 여부로 함께 봐요) */
export function isIos() {
  if (typeof navigator === 'undefined') return false;
  return /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
}

/** 홈 화면에 추가한 앱으로 열었는지 */
export function isStandalone() {
  if (typeof window === 'undefined') return false;
  return window.matchMedia?.('(display-mode: standalone)').matches || window.navigator.standalone === true;
}

/**
 * 이 브라우저에서 웹 푸시를 켤 수 있는지.
 * 'supported' | 'ios-install'(홈 화면에 추가해야 함) | 'insecure'(https가 아님) | 'unsupported'
 */
export function pushSupport() {
  if (typeof window === 'undefined') return 'unsupported';
  if (isIos() && !isStandalone()) return 'ios-install';
  if (!window.isSecureContext) return 'insecure';
  if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) return 'unsupported';
  return 'supported';
}

// ------------------------------------------------------------------ 서비스 워커·구독

/** 앱을 열 때 서비스 워커를 등록해요. 지원하지 않거나 실패해도 앱은 그대로 써요. */
export async function registerServiceWorker() {
  if (typeof navigator === 'undefined' || !('serviceWorker' in navigator) || !window.isSecureContext) return null;
  try {
    return await navigator.serviceWorker.register(SW_URL);
  } catch {
    return null;
  }
}

async function currentSubscription() {
  if (pushSupport() !== 'supported') return null;
  const registration = await navigator.serviceWorker.getRegistration(SW_URL);
  return (await registration?.pushManager.getSubscription()) ?? null;
}

// 브라우저가 푸시 서비스(크롬은 구글 FCM)에 연결하지 못하면 구독이 끝나지 않을 수 있어요. 이만큼 기다리면 실패로 봐요.
const SUBSCRIBE_TIMEOUT_MS = 20_000;

function withTimeout(promise, ms) {
  return Promise.race([promise, new Promise((_, reject) => setTimeout(() => reject(new Error('timeout')), ms))]);
}

/** 서버 공개 키(URL-safe base64) → 브라우저가 받는 바이트 배열 */
export function keyToBytes(base64Url) {
  const base64 = (base64Url + '='.repeat((4 - (base64Url.length % 4)) % 4)).replace(/-/g, '+').replace(/_/g, '/');
  return Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
}

function sameKey(subscription, keyBytes) {
  const current = subscription.options?.applicationServerKey;
  if (!current) return true; // 알 수 없으면 그대로 써요
  const a = new Uint8Array(current);
  return a.length === keyBytes.length && a.every((b, i) => b === keyBytes[i]);
}

function subscriptionBody(subscription) {
  const { endpoint, keys } = subscription.toJSON();
  return { endpoint, keys: { p256dh: keys.p256dh, auth: keys.auth } };
}

/**
 * 지금 이 기기의 알림 상태.
 * { support, permission: 'default'|'granted'|'denied'|null, subscribed: boolean }
 */
export async function pushStatus() {
  const support = pushSupport();
  if (support !== 'supported') return { support, permission: null, subscribed: false };
  const subscribed = Boolean(await currentSubscription().catch(() => null));
  return { support, permission: Notification.permission, subscribed };
}

/**
 * 알림 받기 켜기 — 반드시 버튼 클릭 안에서 불러요(브라우저가 사용자 동작 없이 권한 요청을 막아요).
 * 거부하면 PushApiError(status 'denied'). 서버 키가 바뀌었으면 예전 구독을 지우고 새로 구독해요.
 */
export async function enablePush() {
  const support = pushSupport();
  if (support !== 'supported') throw new PushApiError('이 브라우저에서는 알림을 켤 수 없어요.', support);

  const permission = await Notification.requestPermission();
  if (permission !== 'granted') {
    throw new PushApiError(
      permission === 'denied'
        ? '알림이 차단돼 있어요. 브라우저 설정에서 PillyMate 알림을 허용해 주세요.'
        : '알림 허용을 눌러야 받을 수 있어요.',
      'denied',
    );
  }

  const registration = (await navigator.serviceWorker.getRegistration(SW_URL)) ?? (await navigator.serviceWorker.register(SW_URL));
  await navigator.serviceWorker.ready;
  const { public_key: publicKey } = await request('/push/vapid-public-key', { fallback: '알림 설정을 불러오지 못했어요.' });
  const keyBytes = keyToBytes(publicKey);

  let subscription = await registration.pushManager.getSubscription();
  if (subscription && !sameKey(subscription, keyBytes)) {
    await subscription.unsubscribe().catch(() => {});
    subscription = null;
  }
  if (!subscription) {
    try {
      subscription = await withTimeout(
        registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes }),
        SUBSCRIBE_TIMEOUT_MS,
      );
    } catch {
      // 크롬 시크릿 창은 웹 푸시를 막고(미리 알 방법이 없어요), 브라우저 푸시 서비스에 연결하지 못해도 여기서 실패해요.
      throw new PushApiError('알림을 켜지 못했어요. 시크릿(비공개) 창이 아닌 일반 창에서, 인터넷 연결을 확인한 뒤 다시 시도해 주세요.', 'subscribe');
    }
  }

  await request('/push/subscriptions', { method: 'POST', body: subscriptionBody(subscription), fallback: '알림 받기를 저장하지 못했어요.' });
}

/** 알림 받기 끄기 — 서버에서 이 기기 구독을 지우고 브라우저 구독도 해제해요. */
export async function disablePush() {
  await releasePush({ server: true, strict: true });
}

/**
 * 이 기기의 구독 해제 (로그아웃·탈퇴 때도 써요).
 * server: 서버에도 지울지 (로그인 정보가 있어야 해요). strict: 서버 삭제 실패를 오류로 알릴지.
 */
export async function releasePush({ server = true, strict = false } = {}) {
  const subscription = await currentSubscription().catch(() => null);
  if (!subscription) return;
  if (server && readToken()) {
    try {
      await request('/push/subscriptions', { method: 'DELETE', body: { endpoint: subscription.endpoint } });
    } catch (error) {
      if (strict) throw error;
    }
  }
  await subscription.unsubscribe().catch(() => {});
}

/**
 * 로그인한 상태로 앱을 열 때, 이 기기에 구독이 있으면 지금 계정으로 서버에 다시 알려요.
 * 같은 기기에서 계정이 바뀌었거나 서버 기록이 사라졌어도 알림이 맞는 사람에게 가요. 새로 구독하지는 않아요.
 */
export async function syncPushSubscription() {
  if (!readToken() || pushSupport() !== 'supported' || Notification.permission !== 'granted') return;
  const subscription = await currentSubscription().catch(() => null);
  if (!subscription) return;
  await request('/push/subscriptions', { method: 'POST', body: subscriptionBody(subscription) }).catch(() => {});
}

/** 나에게 테스트 알림 보내기 — { sent, expired, failed } */
export const sendTestPush = () => request('/push/test', { method: 'POST', fallback: '테스트 알림을 보내지 못했어요.' });
