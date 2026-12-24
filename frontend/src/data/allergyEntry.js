/** 알레르기 직접 입력을 나누는 규칙 (아이 정보 화면). 서버의 나누기는 app/services/guide/allergy_entry_split.py에 있어요. */

/** '땅콩, 계란' → ['땅콩', '계란']. 서버(generator.allergy_list)와 같은 기호로 나눠요. */
export const splitByComma = (text) => [...new Set(String(text ?? '').split(/[,，、/·;\n]+/).map((s) => s.trim()).filter(Boolean))];

// 띄어 써도 여러 가지가 아닌 글: 띄어 쓰는 한 이름, '계란 알레르기', 먹은 뒤 반응을 적은 말
const ONE_ENTRY = /^집먼지\s+진드기$|알레르기|알러지|항생제|소염진통제|두드러기|발진|구토|설사|가려|부어|붓|먹|마시|바르|닿/;
// '우유랑 계란'·'우유 및 계란'은 서버가 나눠요. 낱말로 쪼개면 '우유랑'이 칩으로 남아서 묻지 않아요.
const JOINED = /(?:이랑|랑|하고|와)\s|\s(?:과|및|그리고)\s|[가-힣]{2,}과\s/;

/** '우유 계란'처럼 띄어쓰기만 있어 여러 가지일 수 있는 입력인지. */
export const mayBeSeveral = (name) => /\s/.test(name) && !ONE_ENTRY.test(name) && !JOINED.test(name);
