// 유예 마지막 날은 서버가 한국 날짜로 세서 같은 기준으로 봐요. 'YYYY-MM-DD'
const todayInSeoul = () => new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Seoul' });

/**
 * 처방을 올리는 데 필요한 동의 — 서버 동의 상태(child.consent)로 항목별 완료 여부를 정해요.
 * 만 14세 미만: 건강정보 처리 동의 + 법정대리인 확인(이메일 인증)
 * 만 14세 이상: 건강정보 처리 동의 + 아이 본인 동의(법정대리인 확인은 서버가 받지 않아요)
 */
export function requiredConsents(consent) {
  if (!consent) return [];
  const second = consent.child_consent_required
    ? {
        key: 'child',
        label: '아이 본인 동의 (만 14세 이상)',
        // 등록 뒤 만 14세가 된 아이는 유예 기간(grace_until) 동안 서버가 올리기를 허락해요.
        done: consent.child_agreed || Boolean(consent.grace_until && consent.grace_until >= todayInSeoul()),
      }
    : { key: 'guardian', label: '법정대리인 확인 (이메일 인증)', done: consent.guardian_confirmed };
  return [{ key: 'health', label: '건강정보(민감정보) 처리 동의', done: consent.health_agreed }, second];
}

/**
 * 처방을 올릴 수 있나 — 서버 판단에 더해 필요한 동의가 모두 끝났는지 봐요.
 * 서버는 동의 기록이 생기기 전에 등록한 아이의 법정대리인 확인을 미뤄 주지만, 화면은 그 아이도 확인을 마쳐야 올릴 수 있어요.
 */
export const canRegisterPrescription = (consent) =>
  Boolean(consent.can_register_prescription) && requiredConsents(consent).every((item) => item.done);
