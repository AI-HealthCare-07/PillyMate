/**
 * 아직 dev에 없는 수정이 있어야 통과하는 테스트예요. 이유를 남기고 건너뛰어요.
 * 그 PR이 merge되면 해당 줄을 null로 바꿔 주세요(null이면 건너뛰지 않아요). 로컬에서 모두 돌리려면 E2E_ALL=1로 실행해요.
 */
const WAITING = {
  dose: null, // #257 merge 완료
  guide: null, // #260 merge 완료
};
export const waiting = (key) => [Boolean(WAITING[key]) && !process.env.E2E_ALL, WAITING[key] ?? ''];
