/**
 * 보호자 화면 동기화 API — GET /children/versions
 * { "3": { profile, records, doses, as_needed, home_meds, requests } } 내 아이와 공유받은 아이의 영역별 버전 토큰.
 * 값은 '달라졌는지'만 봐요. 달라진 영역만 다시 받아요.
 */
import { request } from './medicationAlarms.js';

export const fetchChildVersions = () =>
  request('/children/versions', { timeoutMs: 10_000, fallback: '새 기록을 확인하지 못했어요.' });
