/**
 * 확정한 처방의 병명·증상 고치기 (명세 PUT /prescriptions/{id}/diagnosis, 2026-12-21).
 *
 * 가이드가 있으면 서버가 같은 가이드를 새 병명으로 다시 만들어 함께 돌려줘요(LLM 1번, 약 20초).
 * LLM이 실패하면 새 병명으로 만든 기본 가이드(status 'fallback')가 와요. 약·복용 일정·알림은 바뀌지 않아요.
 * 주보호자만 고칠 수 있어요(다른 보호자는 서버가 404).
 */
import { handleUnauthorized } from './authSession.js';
import { suggestDiseaseName } from '../data/diseaseNameSuggestion.js';

const UPDATE_TIMEOUT_MS = 90_000; // 가이드를 다시 만들어서 가이드 만들기와 같게 넉넉히 기다려요

export class DiagnosisUpdateError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.name = 'DiagnosisUpdateError';
    this.status = status;
  }
}

async function request(path, { method = 'GET', body, timeoutMs = 20_000, fallback }) {
  const token = sessionStorage.getItem('access_token');
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  let response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });
  } catch (error) {
    throw new DiagnosisUpdateError(
      error.name === 'AbortError' ? '너무 오래 걸려 멈췄어요. 다시 시도해 주세요.' : '서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.',
    );
  } finally {
    clearTimeout(timer);
  }
  if (response.status === 401) handleUnauthorized();
  const data = await response.json().catch(() => null);
  if (response.ok) return data;
  const message = typeof data?.detail === 'string' ? data.detail : fallback;
  throw new DiagnosisUpdateError(message, response.status);
}

/** 지금 저장된 병명·증상·처방전 기호(참고)와 기호 확인 여부. */
export async function fetchDiagnosis(prescriptionId) {
  const data = await request(`/prescriptions/${encodeURIComponent(prescriptionId)}`, { fallback: '처방 정보를 불러오지 못했어요.' });
  const codeNames = data.diagnosis_codes ?? [];
  return {
    disease: data.diagnosis_user_input || '',
    symptoms: data.symptoms ?? [],
    codes: suggestDiseaseName(codeNames),
    codesChecked: Boolean(data.diagnosis_codes_checked),
  };
}

/** body: { diagnosis_user_input, diagnosis_codes_checked, symptoms }. 응답: { prescription, guide } */
export const updateDiagnosis = (prescriptionId, body) =>
  request(`/prescriptions/${encodeURIComponent(prescriptionId)}/diagnosis`, {
    method: 'PUT',
    body,
    timeoutMs: UPDATE_TIMEOUT_MS,
    fallback: '병명을 저장하지 못했어요. 다시 시도해 주세요.',
  });
