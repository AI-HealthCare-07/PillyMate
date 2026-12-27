import { useState } from 'react';
import { MessageSquareText, X } from 'lucide-react';
import { SURVEY_URL } from '../../data/survey.js';
import { IconButton } from '../ui/Button.jsx';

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
 * 참여하기나 닫기를 누르면 이 기기에서는 다시 보이지 않아요(MY 탭 '의견 보내기'는 그대로).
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
    <section aria-labelledby="survey-card-title" className="flex items-start gap-3.5 rounded-2xl border border-line bg-surface p-4">
      <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-mark-soft text-mark-ink" aria-hidden>
        <MessageSquareText size={22} strokeWidth={1.75} />
      </span>
      <div className="min-w-0 flex-1">
        <h2 id="survey-card-title" className="text-16 font-bold">필리메이트를 써 보니 어떠셨나요?</h2>
        <p className="mt-0.5 text-13 text-muted">3분 익명 설문으로 의견을 들려주세요.</p>
        <a
          href={SURVEY_URL}
          target="_blank"
          rel="noopener noreferrer"
          onClick={hide}
          className="mt-3 inline-flex min-h-11 items-center rounded-lg border border-line bg-surface px-4 text-14 font-semibold text-brand hover:bg-paper"
        >
          설문 참여하기<span className="sr-only"> (새 창)</span>
        </a>
      </div>
      <IconButton icon={X} label="설문 안내 닫기" onClick={hide} className="-mr-2 -mt-2" />
    </section>
  );
}
