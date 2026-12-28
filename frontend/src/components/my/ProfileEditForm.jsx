import { useState } from 'react';
import { updateMe } from '../../api/account.js';
import { NAME_MAX, PHONE_PATTERN } from '../../data/accountRules.js';
import { Button } from '../ui/Button.jsx';
import { Field } from '../ui/Field.jsx';

/** 01012345678 → 010-1234-5678 */
export const dashPhone = (phone) => (phone ?? '').replace(/^(01\d)(\d{3,4})(\d{4})$/, '$1-$2-$3');

/**
 * 내 정보 창 안의 수정 칸. 이름과 전화번호만 고쳐요.
 * 이메일은 로그인 아이디라서 여기서 바꾸지 않아요.
 */
export function ProfileEditForm({ me, saving, setSaving, onCancel, onSaved }) {
  const [name, setName] = useState(me.name);
  const [phone, setPhone] = useState(dashPhone(me.phone_number));
  const [errors, setErrors] = useState({});

  async function save(event) {
    event.preventDefault();
    if (saving) return;
    // 고친 칸만 확인하고 보내요. 전화번호가 없던 예전 회원도 이름만 고칠 수 있어요.
    const changes = {};
    if (name.trim() !== me.name) changes.name = name.trim();
    if (phone.trim() !== dashPhone(me.phone_number)) changes.phone_number = phone.trim();
    const found = {};
    if ('name' in changes && (!changes.name || changes.name.length > NAME_MAX)) found.name = `이름을 1~${NAME_MAX}자로 입력해 주세요.`;
    if ('phone_number' in changes && !PHONE_PATTERN.test(changes.phone_number)) found.phone = '올바른 휴대폰 번호를 입력해 주세요.';
    setErrors(found);
    if (Object.keys(found).length) return;
    if (!Object.keys(changes).length) {
      onCancel();
      return;
    }
    setSaving(true);
    try {
      onSaved(await updateMe(changes));
    } catch (error) {
      setErrors({ form: error.message });
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={save} noValidate className="flex flex-col gap-5 p-5">
      <Field label="이름" autoFocus autoComplete="name" value={name} error={errors.name} readOnly={saving} onChange={(e) => setName(e.target.value)} />
      <Field label="전화번호" type="tel" autoComplete="tel" placeholder="010-1234-5678" value={phone} error={errors.phone} readOnly={saving} onChange={(e) => setPhone(e.target.value)} />
      <p className="text-13 text-muted">이메일은 로그인 아이디라서 바꿀 수 없어요.</p>
      {errors.form && <p role="alert" className="text-14 text-danger">{errors.form}</p>}
      <div className="flex gap-2">
        <Button variant="secondary" className="flex-1" disabled={saving} onClick={onCancel}>취소</Button>
        <Button type="submit" className="flex-1" disabled={saving}>{saving ? '저장하고 있어요' : '저장'}</Button>
      </div>
    </form>
  );
}
