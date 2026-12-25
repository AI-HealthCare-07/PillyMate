/** 알레르기 직접 입력을 나누는 규칙 (아이 정보 화면). 서버의 나누기는 app/services/guide/allergy_entry_split.py에 있어요. */

/** '땅콩, 계란' → ['땅콩', '계란']. 서버(generator.allergy_list)와 같은 기호로 나눠요. */
export const splitByComma = (text) => [...new Set(String(text ?? '').split(/[,，、/·;\n]+/).map((s) => s.trim()).filter(Boolean))];

// 알레르기가 없다는 말만 적은 글 ('없어요', '약 알레르기 없음'). 서버(allergy_entry_split.NO_ALLERGY)와 같은 규칙이에요.
const NO_ALLERGY = /^(?:(?:(?:아직|현재|지금|딱히|특별히|따로|전혀|특별한)(?:은|는|까지)?\s*)*(?:(?:(?:약물?|음식|식품)\s*)?(?:알레르기|알러지)|특이\s*사항|해당\s*사항|해당)?(?:은|는|이|가|도)?\s*(?:(?:전혀|딱히|따로|아직|다)\s*)?(?:없음|없어요?|없습니다|없다|없네요|없대요|괜찮음|괜찮아요?|괜찮습니다)\s*[.!~]*|-+)$/;

/** '없어요'·'알레르기 없음'처럼 알레르기가 없다는 말뿐인 입력인지. */
export const saysNoAllergy = (name) => NO_ALLERGY.test(name.trim());

/**
 * '페니실린 알레르기 없음'·'계란은 괜찮아요'처럼 이름과 부정하는 말이 함께 있는 입력인지.
 * '계란 말고는 없어요'처럼 알레르기가 있다는 말일 수도 있어서 빼지 않고 보호자에게 물어요. '아니스'·'아니사키스'는 이름이에요.
 */
export const mayDenyAllergy = (name) => !saysNoAllergy(name) && /없|않|괜찮|아님|아닌|아니(?!스|사키스)/.test(name);

// 띄어 써도 여러 가지가 아닌 글: 띄어 쓰는 한 이름, '계란 알레르기', 먹은 뒤 반응을 적은 말
const ONE_ENTRY = /^집먼지\s+진드기$|알레르기|알러지|항생제|소염진통제|두드러기|발진|구토|설사|가려|부어|붓|먹|마시|바르|닿/;
// '우유랑 계란'·'우유 및 계란'은 서버가 나눠요. 낱말로 쪼개면 '우유랑'이 칩으로 남아서 묻지 않아요.
const JOINED = /(?:이랑|랑|하고|와)\s|\s(?:과|및|그리고)\s|[가-힣]{2,}과\s/;

/** '우유 계란'처럼 띄어쓰기만 있어 여러 가지일 수 있는 입력인지. */
export const mayBeSeveral = (name) => /\s/.test(name) && !ONE_ENTRY.test(name) && !JOINED.test(name);
