import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App.jsx';
import './index.css';
import { registerServiceWorker } from './api/webPush.js';

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <App />
    </BrowserRouter>
  </React.StrictMode>,
);

// 복약 알림(웹 푸시)을 받는 서비스 워커 — 화면을 다 그린 뒤 등록해요. 지원하지 않는 브라우저는 그냥 넘어가요.
window.addEventListener('load', () => {
  registerServiceWorker();
});
