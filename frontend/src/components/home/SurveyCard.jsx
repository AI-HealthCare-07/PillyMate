import { useState } from 'react';
import { MessageSquareText, X } from 'lucide-react';
import { SURVEY_URL, closeSurveyCard, surveyCardClosed } from '../../data/survey.js';

/** 홈: 사용자 설문(구글폼)으로 가는 작은 카드. 닫으면 이 기기에서는 다시 보이지 않아요. 주소가 없으면 안 보여요. */
export function SurveyCard() {
  const [closed, setClosed] = useState(surveyCardClosed);
  if (!SURVEY_URL || closed) return null;

  return (
    <section className="flex items-center gap-3 rounded-2xl border border-line bg-surface p-4 xl:p-5" aria-label="사용자 설문">
      <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-brand-soft text-brand" aria-hidden>
        <MessageSquareText size={22} strokeWidth={1.75} />
      </span>
      <a
        href={SURVEY_URL}
        target="_blank"
        rel="noopener noreferrer"
        className="flex min-w-0 flex-1 flex-col gap-0.5 rounded-md hover:underline"
      >
        <span className="text-15 font-bold">필리메이트를 써 보니 어떠셨나요?</span>
        <span className="text-13 text-muted">3분 익명 설문으로 의견을 들려주세요<span className="sr-only"> (새 창)</span></span>
      </a>
      <button
        type="button"
        onClick={() => {
          closeSurveyCard();
          setClosed(true);
        }}
        aria-label="설문 카드 닫기"
        className="flex size-11 shrink-0 items-center justify-center rounded-md text-muted hover:bg-sunk"
      >
        <X size={18} aria-hidden />
      </button>
    </section>
  );
}
