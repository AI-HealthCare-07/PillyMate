// PillyMate 서비스 워커: 웹 푸시를 받아 알림을 띄운다.

// 새 버전이 설치되면 기다리지 않고 바로 적용 (개발 중 sw.js 수정이 바로 반영되도록)
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

// 푸시를 받으면 알림 띄우기. 서버는 {"title": "...", "body": "..."} JSON으로 보낸다.
self.addEventListener("push", (event) => {
  console.log("[sw] push 받음:", event.data ? event.data.text() : "(내용 없음)");
  let title = "PillyMate";
  let body = "💊 약 먹일 시간이에요";

  if (event.data) {
    const text = event.data.text();
    try {
      const data = JSON.parse(text);
      title = data.title ?? title;
      body = data.body ?? body;
    } catch {
      body = text;
    }
  }

  event.waitUntil(
    self.registration
      // icon: 알림창 아이콘, badge: 안드로이드 상단 작은 아이콘, tag: 같은 알림이 여러 번 쌓이지 않게 새 알림으로 바꿔요
      .showNotification(title, { body, icon: "/icons/icon-192.png", badge: "/icons/badge-72.png", tag: "pillymate-dose", renotify: true })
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
