/**
 * 사용자 설문(구글폼) 주소 — frontend/.env 의 VITE_SURVEY_URL로 넣어요.
 * 비어 있거나 https 주소가 아니면 설문 링크(MY 탭 '의견 보내기', 홈 설문 카드)를 보이지 않아요.
 * 설문은 익명이고 앱 데이터와 연결하지 않아요(주소에 아이·보호자 정보를 붙이지 않아요).
 */
const raw = (import.meta.env.VITE_SURVEY_URL ?? '').trim();
export const SURVEY_URL = /^https:\/\/\S+$/.test(raw) ? raw : '';

const DISMISS_KEY = 'pillymate.surveyCardClosed';

/** 홈 설문 카드를 닫았는지 (이 기기에서만 기억해요) */
export const surveyCardClosed = () => {
  try {
    return localStorage.getItem(DISMISS_KEY) === SURVEY_URL;
  } catch {
    return false;
  }
};

export const closeSurveyCard = () => {
  try {
    localStorage.setItem(DISMISS_KEY, SURVEY_URL); // 설문 주소가 바뀌면 다시 보여요
  } catch {
    // 저장소를 못 쓰면 이번 화면에서만 닫혀요
  }
};
