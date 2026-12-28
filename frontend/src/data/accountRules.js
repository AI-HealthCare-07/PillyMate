/** 가입, 로그인, 비밀번호 다시 정하기, 내 정보 수정이 함께 쓰는 입력 규칙 */

// 서버와 같이 영문·숫자·기호만 받아요(app/dtos/auth.py).
export const EMAIL_PATTERN = /^[!-?A-~]+@[!-?A-~]+\.[!-?A-~]+$/;
export const PASSWORD_PATTERN = /^(?=.*[A-Z])(?=.*[a-z])(?=.*[0-9])(?=.*[^a-zA-Z0-9]).{8,}$/;
export const PASSWORD_HELP = '8자 이상, 대문자, 소문자, 숫자, 특수문자를 포함해 주세요.';
export const PHONE_PATTERN = /^(010-\d{4}-\d{4}|010\d{8}|\+8210\d{8})$/;
export const NAME_MAX = 20;
