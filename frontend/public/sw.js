// PillyMate 서비스 워커: 웹 푸시를 받아 알림을 띄운다.

// 새 버전이 설치되면 기다리지 않고 바로 적용 (개발 중 sw.js 수정이 바로 반영되도록)
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

// 브라우저 저장소가 답하지 않으면 3초만 기다린다. 끝없이 기다리면 알림이 뜨지 않거나 눌러도 앱이 열리지 않는다.
const STORAGE_LIMIT_MS = 3000;
function withinLimit(promise) {
  let timer;
  const limit = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error("저장소가 답하지 않음")), STORAGE_LIMIT_MS);
  });
  return Promise.race([promise, limit]).finally(() => clearTimeout(timer));
}

async function readPreview() {
  const cache = await caches.open("pillymate-notification-settings");
  const setting = await cache.match("/notification-preview-setting");
  return (await setting?.text()) ?? "false";
}

// 푸시를 받으면 알림 띄우기. 서버는 {"title", "body", "tag"?, "child_id"?, "summary"?, "view"?} JSON으로 보낸다.
// child_id: 누르면 열 아이. summary: 약 이름을 뺀 글. view: 홈 대신 열 화면("daycare": 기록의 어린이집 탭).
// 예전 서버의 푸시에는 셋 다 없다.
self.addEventListener("push", (event) => {
  console.log("[sw] push 받음");
  let title = "PillyMate";
  let body = "💊 약 챙길 시간이에요";
  let tag = null;
  let childId = null;
  let summary = null;
  let view = null;

  if (event.data) {
    const text = event.data.text();
    try {
      const data = JSON.parse(text);
      title = data.title ?? title;
      body = data.body ?? body;
      tag = data.tag ?? null;
      if (/^[1-9]\d*$/.test(String(data.child_id ?? ""))) childId = String(data.child_id);
      if (typeof data.summary === "string") summary = data.summary;
      if (data.view === "daycare") view = data.view;
    } catch {
      body = text;
    }
  }

  // icon: 알림창 아이콘, badge: 안드로이드 상단 작은 아이콘
  const options = { body, icon: "/icons/icon-192.png", badge: "/icons/badge-72.png" };
  // tag: 서버가 처방 × 시각마다 다르게 보내요(dose-처방ID-HHMM). 같은 tag만 새 알림으로 바뀌고,
  // 아이 둘의 08:00 알림이나 못 본 아침 알림은 그대로 남아요. renotify는 tag가 있을 때만 쓸 수 있어요.
  if (tag) {
    options.tag = tag;
    options.renotify = true;
  }
  if (childId) options.data = view ? { childId, view } : { childId };

  event.waitUntil(
    (async () => {
      // "name": 아이 이름만, "true": 이름과 약 이름, "false"나 없음(기본): 모두 숨김
      let preview = "false";
      try {
        preview = await withinLimit(readPreview());
      } catch {
        preview = "false"; // 설정을 못 읽으면 숨긴다
      }
      if (preview === "name" && summary) {
        title = "PillyMate";
        options.body = summary;
      } else if (preview !== "true") {
        title = "PillyMate";
        const kind = typeof tag === "string" ? tag.split("-")[0] : "";
        options.body = kind === "dose" ? "💊 약 챙길 시간이에요"
          : kind === "request" ? "📋 투약확인서가 도착했어요"
            : "새로운 알림이 있어요. 앱에서 확인해 주세요.";
      }
      return self.registration.showNotification(title, options);
    })()
      .then(() => console.log("[sw] 알림 표시 완료"))
      .catch((err) => console.error("[sw] 알림 표시 실패:", err)),
  );
});

// 로그인 없이 여는 화면(교사, 돌보미, 아이 동의, 초대). 다른 사람이 보는 창일 수 있어 여기로 아이를 열지 않는다.
const PUBLIC_PATHS = ["/share/medication-request", "/share/temporary", "/child-consent", "/invite"];

/** 알림을 눌렀을 때 앞으로 가져올 창: 보고 있는 창, 화면에 보이는 창, 첫 창 순서. 없으면 null. */
function pickWindow(windows) {
  const mine = windows.filter((w) => {
    const url = new URL(w.url);
    return url.origin === self.location.origin && !PUBLIC_PATHS.includes(url.pathname);
  });
  return mine.find((w) => w.focused) ?? mine.find((w) => w.visibilityState === "visible") ?? mine[0] ?? null;
}

/** 새로 여는 창이 읽어 갈 아이 번호 (frontend/src/state/pushTarget.js). 주소에 붙이면 접속 기록에 남고, 첫 화면만 여는 아이폰도 있다. */
async function savePushTarget(target, isLate = () => false) {
  const cache = await caches.open("pillymate-push-target");
  if (isLate()) return;
  await cache.put("/push-target", new Response(JSON.stringify(target)));
  if (!isLate()) return;
  // 앱을 이미 연 뒤에 저장됐다. 남겨 두면 나중에 갑자기 아이가 바뀐다. 그사이 새로 누른 번호는 지우지 않는다
  const saved = await (await cache.match("/push-target"))?.json();
  if (saved?.at === target.at) await cache.delete("/push-target");
}

/** 이미 열린 창이 있으면 그 창을 앞으로, 없으면 새로 연다. 아이 번호가 있으면 앱이 그 아이의 홈(view가 있으면 그 화면)을 연다. */
async function openFromNotification(notification) {
  notification.close();
  const childId = notification.data?.childId ?? null;
  const { view } = notification.data ?? {}; // 없으면 undefined라 아래에서 빠진다
  const at = Date.now();
  const target = pickWindow(await self.clients.matchAll({ type: "window", includeUncontrolled: true }));
  if (target) {
    // 창을 앞으로 가져오지 못해도 아이는 바뀌게 먼저 알린다
    if (childId) target.postMessage({ type: "pillymate:push-target", childId, at, view });
    try {
      return await target.focus();
    } catch {
      // 아래에서 새로 연다
    }
  }
  if (childId) {
    let late = false;
    await withinLimit(savePushTarget({ childId, at, view }, () => late)).catch(() => {}); // 저장이 막혀도 앱은 연다
    late = true;
  }
  return self.clients.openWindow("/").catch(() => null);
}

self.addEventListener("notificationclick", (event) => {
  event.waitUntil(openFromNotification(event.notification));
});
