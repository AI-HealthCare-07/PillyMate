/** 약 검색 API (GET /api/v1/drugs/search) — S-04 약 카드에서 제품을 고를 때 써요. */
import { handleUnauthorized } from './authSession.js';

const ENDPOINT = '/api/v1/drugs/search';
export const MIN_QUERY_LENGTH = 2; // 서버(drug_search.MIN_QUERY_LEN)와 같게

/**
 * 약 이름 일부로 후보 제품을 찾아요.
 * 실패해도 빈 목록을 돌려줘요 — 검색이 안 돼도 보호자는 이름을 직접 적어 확정할 수 있어야 해요.
 * 다만 로그인이 만료됐으면(401) 확정도 할 수 없으니 로그인 화면으로 보내요.
 * @returns {Promise<Array<{item_seq: string, name: string, official_name: string, ingredient: string}>>}
 */
export async function searchDrugs(query, { signal, limit = 8 } = {}) {
  const q = String(query ?? '').trim();
  if (q.length < MIN_QUERY_LENGTH) return [];
  const token = sessionStorage.getItem('access_token');
  const params = new URLSearchParams({ q, limit: String(limit) });
  try {
    const response = await fetch(`${ENDPOINT}?${params}`, {
      signal,
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (response.status === 401) handleUnauthorized();
    if (!response.ok) return [];
    return await response.json();
  } catch (error) {
    if (error.name === 'AbortError') throw error; // 더 새로운 검색이 시작돼 취소된 것 — 부르는 쪽이 무시해요
    return [];
  }
}
