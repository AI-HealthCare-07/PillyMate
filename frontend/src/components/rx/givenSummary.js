/** 체크 시각(ISO) → '오전 11:00' (한국 시간) */
export const checkedClock = (iso) =>
  new Date(iso).toLocaleTimeString('ko-KR', { hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Seoul' });

/**
 * 먹인 약들의 '누가·언제'를 한 줄로 — 약마다 되풀이하지 않고 묶음에 한 번만 적어요.
 * entries: [{ at: ISO, who: '부보호자 김OO' | null, when?: '12월 17일에 체크' }] (먹인 약만), total: 그 묶음의 약 수
 *   when을 주면 시각 대신 그 글을 써요(다른 날 체크한 기록 등).
 * 한 사람이 한 번에 다 먹였으면 '먹였어요 · 부보호자 김OO · 오전 11:00',
 * 나눠 먹였거나 일부만 먹였으면 '먹였어요 · 주보호자 이OO 오전 8:00 (2개), 할머니 오전 11:00 (1개)'.
 * done: 약 종류에 맞는 말(careVerb: 먹였어요·발랐어요·사용했어요·챙겼어요).
 * bare: '다 먹였어요' 제목 아래에 붙일 때 — 한 사람이 다 먹였으면 '부보호자 김OO · 오전 11:00'만 돌려줘요.
 */
export function givenSummary(entries, total, { bare = false, done = '먹였어요' } = {}) {
  const checked = entries.filter((e) => e.at);
  if (!checked.length) return '';
  const groups = new Map();
  const whenOf = (e) => e.when ?? checkedClock(e.at);
  for (const e of checked) {
    const key = [e.who, whenOf(e)].filter(Boolean).join(' ');
    groups.set(key, (groups.get(key) ?? 0) + 1);
  }
  if (groups.size === 1 && checked.length === total) {
    const [e] = checked;
    const who = [e.who, whenOf(e)].filter(Boolean).join(' · ');
    return bare ? who : `${done} · ${who}`;
  }
  return `${done} · ${[...groups].map(([key, n]) => `${key} (${n}개)`).join(', ')}`;
}
