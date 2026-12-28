/**
 * 푸시를 누르면 열 아이 번호를 앱까지 넘겨요. 투약확인서 푸시는 열 화면(view: 'daycare')도 함께 넘겨요.
 *
 * 서비스 워커(public/sw.js) → 열린 창이면 메시지, 새 창이면 Cache Storage → 이 탭의 sessionStorage → PushChildOpener.
 * 아이 번호와 누른 시각만 두고 이름이나 약은 두지 않아요. 주소에도 넣지 않아요(접속 기록에 남지 않게).
 * 누른 지 10분이 지나면 버려요. 한참 뒤에 로그인했을 때 갑자기 아이가 바뀌지 않게요.
 */
const CACHE_NAME = 'pillymate-push-target'; // sw.js와 같은 이름
const CACHE_KEY = '/push-target';
const SESSION_KEY = 'pillymate.pushChild';
const MESSAGE_TYPE = 'pillymate:push-target';
const MAX_AGE_MS = 10 * 60_000;

const listeners = new Set();

function valid(value, now) {
  if (!/^[1-9]\d*$/.test(String(value?.childId ?? '')) || typeof value.at !== 'number') return null;
  if (now - value.at > MAX_AGE_MS) return null;
  const target = { childId: String(value.childId), at: value.at };
  return value.view === 'daycare' ? { ...target, view: value.view } : target;
}

/** 이 탭이 들고 있는 번호. 없거나 10분이 지났으면 null. */
export function heldPushTarget(now = Date.now()) {
  try {
    return valid(JSON.parse(sessionStorage.getItem(SESSION_KEY)), now);
  } catch {
    return null;
  }
}

function hold(target) {
  try {
    if (target) sessionStorage.setItem(SESSION_KEY, JSON.stringify(target));
    else sessionStorage.removeItem(SESSION_KEY);
  } catch {
    // 저장이 막힌 브라우저에서는 로그인 화면을 거치면 이어지지 않아요.
  }
}

/** 서비스 워커의 메시지를 들어요. main.jsx에서 한 번 불러요. 앱 화면이 아직 없어도 번호를 놓치지 않아요. */
export function listenPushTarget() {
  if (typeof navigator === 'undefined' || !navigator.serviceWorker) return;
  navigator.serviceWorker.addEventListener('message', ({ data }) => {
    if (data?.type !== MESSAGE_TYPE) return;
    const target = valid(data, Date.now());
    if (!target) return;
    hold(target);
    listeners.forEach((listener) => listener(target));
  });
}

/** 메시지로 새 번호가 오면 listener(target)을 불러요. 반환값을 부르면 그만 들어요. */
export function subscribePushTarget(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** 새 창을 열며 남긴 번호를 한 번만 꺼내요. 창이 둘이면 먼저 지운 창만 써요. */
async function takeCached(now) {
  try {
    const cache = await caches.open(CACHE_NAME);
    const saved = await cache.match(CACHE_KEY);
    if (!saved) return null;
    const value = await saved.json().catch(() => null);
    return (await cache.delete(CACHE_KEY)) ? valid(value, now) : null;
  } catch {
    return null; // Cache Storage를 못 쓰는 브라우저
  }
}

let usedAt = 0; // 다 쓴 번호를 누른 시각. 그보다 먼저 누른 번호는 버려요.
let clears = 0; // 모두 지운 횟수

async function takeLatest(now) {
  const before = clears;
  const found = await takeCached(now);
  // 저장소가 늦게 답하면 그사이 더 나중에 누른 아이를 이미 열었거나 로그아웃했을 수 있어요. 그때는 되살리지 않아요.
  const cached = before === clears && found?.at > usedAt ? found : null;
  const held = heldPushTarget(now);
  const latest = cached && held ? (cached.at >= held.at ? cached : held) : cached ?? held;
  hold(latest);
  return latest;
}

let taking = null;
/**
 * 기다리는 번호 가운데 나중에 누른 것. 이 탭에 옮겨 두고 돌려줘요. 다 쓰면 finishPushTarget으로 지워요.
 * 저장소가 느리면 main.jsx가 꺼내는 중에 화면도 꺼내요. 한쪽만 받지 않게 같은 결과를 나눠요.
 */
export function takePushTarget(now = Date.now()) {
  taking ??= takeLatest(now).finally(() => { taking = null; });
  return taking;
}

/** 누른 시각이 at인 번호를 다 썼어요. 그 번호와 먼저 누른 번호만 지우고, 새 창용 저장소에 있는 더 나중 번호는 남겨요. */
export async function finishPushTarget(at) {
  usedAt = Math.max(usedAt, at ?? 0, heldPushTarget()?.at ?? 0);
  hold(null);
  try {
    const cache = await caches.open(CACHE_NAME);
    const saved = await (await cache.match(CACHE_KEY))?.json().catch(() => null);
    if (!(saved?.at > usedAt)) await cache.delete(CACHE_KEY);
  } catch {
    // Cache Storage를 못 쓰는 브라우저
  }
}

/** 로그아웃하거나 계정이 바뀌었을 때 — 이 탭과 새 창용 저장소의 번호를 모두 지워요. */
export async function clearPushTarget() {
  clears += 1;
  hold(null);
  try {
    await (await caches.open(CACHE_NAME)).delete(CACHE_KEY);
  } catch {
    // Cache Storage를 못 쓰는 브라우저
  }
}

/**
 * 푸시의 아이로 옮길지 정해요. 위에서부터 처음 맞는 것을 따라요.
 * refresh: 아이 목록을 새로 받는 중 'pending' | 받음 'fresh' | 못 받음 'failed'. inList: 새 목록에 그 아이가 있는지.
 * samePlace: 이미 그 아이의 홈(또는 푸시가 열 화면)인지. labels: 옮기면 사라지는 값의 이름.
 */
export function decidePushMove({ signedIn, refresh, inList, samePlace, labels }) {
  if (!signedIn || refresh === 'pending') return 'wait';
  // 갖고 있던 목록에 있어도 옮기지 않아요. 방금 공유가 해제됐을 수 있어요.
  if (refresh === 'failed') return 'failed';
  if (!inList) return 'missing';
  if (samePlace) return 'stay';
  return labels.length ? 'ask' : 'move';
}
