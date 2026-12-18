/** 약 개수가 아니라 아직 다 먹지 않은 때를 세요. 기록을 못 받았으면 요약을 숨겨요. */
export function doseSummary(slots, { loaded, error }) {
  if (!loaded || error) return null;
  // 필요할 때 먹는 약은 일정에 없어요. '먹을 약이 없다'고 하지 않아요.
  if (!slots.length) return '오늘 예정된 약이 없어요';
  const remaining = slots.filter((slot) => !slot.done).length;
  return remaining ? `오늘 ${remaining}번 남았어요` : '오늘 다 먹었어요';
}
