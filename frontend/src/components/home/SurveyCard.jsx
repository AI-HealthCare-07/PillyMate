import { useState } from 'react';
import { ChevronRight } from 'lucide-react';
import { SURVEY_URL } from '../../data/survey.js';

// 12/27: 설문 주소가 잘못 배포된 동안 누른 사람은 설문을 못 열고 카드만 사라져서, 키를 바꿔 모두에게 한 번 더 보여요.
const KEY = 'pillymate.surveyCardHidden.2';

function isHidden() {
  try {
    return localStorage.getItem(KEY) === '1';
  } catch {
    return false;
  }
}

/**
 * 홈의 보호자 설문 안내 카드. 처방을 한 번이라도 올린 뒤에만 홈에서 그려요.
 * 누르면 이 기기에서는 다시 보이지 않아요(MY 탭 '의견 보내기'는 그대로).
 * 설문은 익명이라 제출했는지는 알 수 없고, 주소에 아이·보호자 정보를 붙이지 않아요.
 */
export function SurveyCard() {
  const [hidden, setHidden] = useState(isHidden);
  if (!SURVEY_URL || hidden) return null;

  const hide = () => {
    try {
      localStorage.setItem(KEY, '1');
    } catch {
      // 저장하지 못하는 브라우저에서는 이번 화면에서만 숨겨요.
    }
    setHidden(true);
  };

  return (
    <a
      href={SURVEY_URL}
      target="_blank"
      rel="noopener noreferrer"
      onClick={hide}
      className="flex min-h-[76px] items-center gap-3 rounded-2xl border border-line bg-surface p-4 shadow-card transition-colors hover:bg-paper"
    >
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="text-16 font-semibold">3분 익명 설문<span className="sr-only"> (새 창)</span></span>
        <span className="text-13 text-muted">써 보니 어떠셨나요?</span>
      </span>
      <ChevronRight size={18} className="shrink-0 text-muted" aria-hidden />
    </a>
  );
}
