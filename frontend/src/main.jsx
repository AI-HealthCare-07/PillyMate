import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App.jsx';
import './index.css';
import { registerServiceWorker } from './api/webPush.js';
import { listenPushTarget, takePushTarget } from './state/pushTarget.js';

// 복약 푸시를 눌러 열렸으면 그 아이의 번호를 먼저 꺼내요. 그래야 전에 보던 아이가 먼저 보이지 않아요.
// 저장소가 답하지 않아도 앱은 열리게 0.5초만 기다려요.
listenPushTarget();
Promise.race([takePushTarget(), new Promise((resolve) => setTimeout(resolve, 500))]).then(() => {
  ReactDOM.createRoot(document.getElementById('root')).render(
    <React.StrictMode>
      <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <App />
      </BrowserRouter>
    </React.StrictMode>,
  );
});

// 복약 알림(웹 푸시)을 받는 서비스 워커 — 화면을 다 그린 뒤 등록해요. 지원하지 않는 브라우저는 그냥 넘어가요.
window.addEventListener('load', () => {
  registerServiceWorker();
});
