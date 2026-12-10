// PillyMate 서비스 워커: 웹 푸시를 받아 알림을 띄운다.

// 새 버전이 설치되면 기다리지 않고 바로 적용 (개발 중 sw.js 수정이 바로 반영되도록)
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

// 푸시를 받으면 알림 띄우기. 서버는 {"title": "...", "body": "...", "tag": "..."} JSON으로 보낸다 (tag는 없을 수도 있음).
self.addEventListener("push", (event) => {
  console.log("[sw] push 받음");
  let title = "PillyMate";
  let body = "💊 약 먹일 시간이에요";
  let tag = null;

  if (event.data) {
    const text = event.data.text();
    try {
      const data = JSON.parse(text);
      title = data.title ?? title;
      body = data.body ?? body;
      tag = data.tag ?? null;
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

  event.waitUntil(
    (async () => {
      let preview = false;
      try {
        const cache = await caches.open("pillymate-notification-settings");
        const setting = await cache.match("/notification-preview-setting");
        preview = (await setting?.text()) === "true";
      } catch {
        preview = false;
      }
      if (!preview) {
        title = "PillyMate";
        options.body = typeof tag === "string" && tag.startsWith("dose-")
          ? "💊 약 먹일 시간이에요"
          : "새로운 알림이 있어요. 앱에서 확인해 주세요.";
      }
      return self.registration.showNotification(title, options);
    })()
      .then(() => console.log("[sw] 알림 표시 완료"))
      .catch((err) => console.error("[sw] 알림 표시 실패:", err)),
  );
});

// 알림을 클릭하면 PillyMate 열기 — 이미 열린 창이 있으면 그 창을 앞으로 가져오고, 없으면 새로 열어요.
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((windows) => {
      const open = windows.find((w) => new URL(w.url).origin === self.location.origin);
      return open ? open.focus() : self.clients.openWindow("/");
    }),
  );
});
