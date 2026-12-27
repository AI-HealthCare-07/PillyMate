// DUR 판정·원문은 서버 결과 그대로 두고, 화면에서 보호자 행동 안내만 더해요.
export function durTabooDescription({ conditions, hasUnconditional }) {
  return conditions.length && !hasUnconditional
    ? '식약처 DUR에 조건이 있는 병용금기로 등록된 조합이에요.'
    : '식약처 DUR에 함께 쓰면 안 되는 조합(병용금기)으로 등록돼 있어요.';
}

export function durTabooGuidance(findings) {
  const tabooFindings = findings.filter((x) => x.kind === 'dur_taboo');
  if (!tabooFindings.length) return null;
  const homeOnly = tabooFindings.every((x) => x.a?.source === 'home' && x.b?.source === 'home');
  return {
    consult: homeOnly
      ? '다음 사용 전에 약사에게 함께 사용해도 되는지 꼭 확인해 주세요.'
      : '이 안내만으로 처방받은 약을 임의로 중단하거나 변경하지 마세요. 다음 사용 전에 처방한 의료기관이나 약사에게 함께 사용해도 되는지 꼭 확인해 주세요.',
    emergency: '심한 호흡곤란이나 의식 소실 등 응급 증상이 있으면 상담을 기다리지 말고 즉시 119에 연락해 주세요. 이 안내 때문에 응급처치를 늦추지 마세요.',
  };
}
