/**
 * 사용자 설문(구글폼) 주소 — frontend/.env 의 VITE_SURVEY_URL로 넣어요.
 * 비어 있거나 https 주소가 아니면 홈 설문 카드와 MY 탭 '의견 보내기'를 보이지 않아요.
 * 원하는 사람만 참여하도록 화면을 가리는 팝업 대신, 닫을 수 있는 홈 카드(SurveyCard)와 MY 탭에만 둬요.
 * 설문은 익명이고 앱 데이터와 연결하지 않아요(주소에 아이·보호자 정보를 붙이지 않아요).
 */
const raw = (import.meta.env.VITE_SURVEY_URL ?? '').trim();
export const SURVEY_URL = /^https:\/\/\S+$/.test(raw) ? raw : '';

