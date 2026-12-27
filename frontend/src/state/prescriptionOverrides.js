/**
 * 저장 직후의 임시 처방·가이드·알림 값은 그 저장 이후 시작한 서버 조회가 성공할 때까지만 쓴다.
 * 아이별 조회 번호를 비교한다. 버전 토큰은 해시라 크기를 비교할 수 없다.
 * pending(서버 응답 전)은 afterRead가 null이므로 이전 조회가 끝나도 유지한다.
 */
export function retirePrescriptionOverrides(state, recordReads) {
  const settled = (marks) => new Set(Object.entries(marks).filter(([, { childId, afterRead }]) =>
    afterRead !== null && (recordReads[childId] ?? 0) > afterRead
  ).map(([id]) => id));
  const prescriptions = settled(state.prescriptionReads);
  const alarms = settled(state.alarmReads);
  if (!prescriptions.size && !alarms.size) return state;
  const without = (obj, ids) => Object.fromEntries(Object.entries(obj).filter(([id]) => !ids.has(id)));
  return {
    ...state,
    visits: state.visits.filter((v) => !prescriptions.has(v.id)),
    courses: state.courses.filter((c) => !prescriptions.has(c.visitId)),
    guides: state.guides.filter((g) => !prescriptions.has(g.visitId)),
    prescriptionReads: without(state.prescriptionReads, prescriptions),
    alarmEnabled: without(state.alarmEnabled, alarms),
    alarmTimes: without(state.alarmTimes, alarms),
    alarmReads: without(state.alarmReads, alarms),
  };
}
