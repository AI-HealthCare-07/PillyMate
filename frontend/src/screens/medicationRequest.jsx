// 투약의뢰서(보호자) → 공유 링크 → 투약확인서(교사) → 결과 확인(보호자).
// 참고: 2026년도 보육사업안내 서식 Ⅱ-4(투약의뢰서 및 투약확인서) 구성 — 위는 보호자 작성, 아래는 교사 작성.
// 원칙
// - 약 종류·1회 용량·보관 방법은 투약의뢰서 칸 채우기 API(GET /prescriptions/{id}/medication-request)와 같은 값을 써요.
//   보낼 때는 서버가 처방에서 다시 찾아 남겨요. 없으면 '확인 필요'로 두고 지어내지 않아요.
// - 이미 먹였다고 체크한 약과 필요할 때 먹는 약은 넣지 않아요(서버도 한 번 더 막아요).
// - 의뢰서를 보내거나 교사가 결과를 보내도 복약 체크(먹였어요)는 바뀌지 않아요.
// - 병명은 문서에 넣지 않아요(증상은 보호자가 직접 적어요). 교사에게는 아이 이름과 의뢰서 내용만 보여요.
import { Fragment, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { AlertTriangle, Check, ChevronLeft, Clock, Copy, Eye, FileText, Info, Link2, Maximize2, Minus, PenLine, Plus, Printer, RotateCcw, Send, Share2, Trash2 } from 'lucide-react';
import { AppShell, Body, PageHero } from '../components/ui/layout.jsx';
import { insetDivider } from '../components/my/MyRows.jsx';
import { Button } from '../components/ui/Button.jsx';
import { AlertDialog } from '../components/ui/AlertDialog.jsx';
import { fetchPrescriptionDetail } from '../api/prescriptionRecords.js';
import { careKind } from '../components/rx/careVerb.js';
import {
  createMedicationRequest, deleteMedicationRequest, fetchMedicationRequest, fetchMedicationRequestForm, fetchMedicationRequests, fetchSharedRequest, renewMedicationRequestShare, sharePathOf, stopMedicationRequestShare, shareTokenOf, shareUrlOf, submitSharedResult,
} from '../api/medicationRequests.js';
import { dateParts, hhmm, shiftDays, useRecords, useToday } from '../state/records.jsx';
import { useSelectedChild } from '../state/selectedChild.jsx';
import { useUnsaved } from '../state/unsaved.js';
import { isPhone, pageToPdf, savePdf } from '../data/pagePdf.js';
import { DialogActions } from '../components/ui/DialogActions.jsx';
import { useReveal } from '../components/ui/useReveal.js';
import { Pager, pageOf } from '../components/ui/Pager.jsx';

const SLOT_ORDER = ['아침', '점심', '저녁', '자기 전'];
const DOC_NAME = { PRESCRIPTION: '처방전', PILL_BAG: '약봉투' };
const NEED = '확인 필요';
const STATUS_LABEL = { given: '투약 완료', partial: '일부 투약', not: '미투약' };
const RESULT_KEY = { GIVEN: 'given', PARTIAL: 'partial', NOT_GIVEN: 'not' };
const RESULT_VALUE = { given: 'GIVEN', partial: 'PARTIAL', not: 'NOT_GIVEN' };
/** 한국 시간 오늘(YYYY-MM-DD)과 지금(HH:MM). 교사 화면은 기록 Provider 밖이라 따로 구해요. 서버도 같은 기준으로 한 번 더 막아요. */
const kstToday = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Seoul' }).format(new Date());
const kstNowHHMM = () => new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Seoul', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(new Date());
/** 공유 링크 마감(투약일 다음 날 23:59)이 지났는지 */
const isPast = (iso) => Boolean(iso) && new Date(iso).getTime() < Date.now();
const fullDate = (key) => { const p = dateParts(key); return `${p.year}년 ${p.month}월 ${p.day}일 (${p.weekday})`; };
const shortDate = (key) => { const p = dateParts(key); return `${p.month}월 ${p.day}일 (${p.weekday})`; };
const isAsNeededUsage = (usage) => /열|필요|아플|통증/.test(usage ?? '');
/** 문서·공유용 처방 표시 — 병명은 빼고 병원·날짜·문서 종류만 */
const rxLabel = (rx) => [rx.hospital, rx.start && `${dateParts(rx.start).month}월 ${dateParts(rx.start).day}일`, DOC_NAME[rx.sourceType] ?? '처방'].filter(Boolean).join(', ');
/** 서버와 처방 기록이 준 글은 가운뎃점으로 이어져 있어요. 화면과 문서에서는 쉼표로 보여요. */
const withCommas = (text) => String(text ?? '').replace(/\s*·\s*/g, ', ');
const dateTime = (iso) => new Date(iso).toLocaleString('ko-KR', { month: 'long', day: 'numeric', hour: '2-digit', minute: '2-digit' });
const inputCls = 'h-12 w-full min-w-0 rounded-lg border border-edge bg-surface px-3.5 text-16 outline-none focus:border-brand focus:ring-2 focus:ring-brand-soft';

/** 서버 응답 → 화면 모양. 비어 있는 약 정보(null)는 '확인 필요'예요. */
function fromServer(r) {
  const confirmed = r.status === 'CONFIRMED';
  return {
    id: r.request_id,
    childId: r.child_id ? String(r.child_id) : null,
    childName: r.child_name,
    date: r.request_date,
    daycare: r.daycare_name ?? '',
    klass: r.class_name ?? '',
    symptom: r.symptom,
    allergy: r.allergy ?? '',
    note: r.note ?? '',
    guardian: r.guardian_name,
    phone: (r.guardian_phone ?? '').replace(/^(01\d)(\d{3,4})(\d{4})$/, '$1-$2-$3'), // 서버는 숫자만 저장해요
    sign: r.guardian_signature,
    // 결과 없이 링크 마감이 지나면 '링크 만료' — 확인 대기와 나누고, 미투약으로 보지 않아요.
    status: confirmed ? 'done' : isPast(r.share_expires_at) ? 'expired' : 'requested',
    shareExpiresAt: r.share_expires_at ?? null,
    // 보호자가 공유를 멈췄는지(교사 화면 응답에는 없어요 → 살아 있는 링크로 봐요)
    shareActive: r.share_active ?? true,
    items: r.items.map((it) => ({
      key: String(it.item_id),
      itemId: it.item_id,
      slot: it.slot,
      time: it.request_time,
      name: it.medication_name,
      kind: it.dosage_kind ?? NEED,
      amount: it.dose_text ?? NEED,
      method: it.method_text ? withCommas(it.method_text) : NEED,
      storage: it.storage_text ?? NEED,
      rx: { visitId: `rx${it.prescription_id}`, hospital: it.hospital_name, start: it.prescription_date, sourceType: it.source_type },
    })),
    result: confirmed
      ? {
        teacher: r.teacher_name,
        sign: r.teacher_signature,
        note: r.teacher_note ?? '',
        at: r.confirmed_at,
        items: r.items.map((it) => ({ key: String(it.item_id), status: RESULT_KEY[it.result], time: it.given_time ?? '', amount: it.given_amount ?? '', reason: it.result_reason ?? '' })),
      }
      : null,
  };
}

/** 결과 문장 — 0개인 결과는 빼고 이어 써요. '맡긴 3개 중 2개는 먹였고, 1개는 못 먹였어요.' */
function resultSentence(s) {
  if (!s.not && !s.partial) return `맡긴 약 ${s.total}개를 모두 먹였어요.`;
  const parts = [[s.given, '먹였고', '먹였어요'], [s.partial, '일부만 먹였고', '일부만 먹였어요'], [s.not, '못 먹였고', '못 먹였어요']].filter(([n]) => n);
  return `맡긴 ${s.total}개 중 ${parts.map(([n, mid, end], i) => `${n}개는 ${i === parts.length - 1 ? end : mid}`).join(', ')}.`;
}

function resultSummary(req) {
  if (!req?.result) return null;
  const s = { given: 0, partial: 0, not: 0, total: req.items.length };
  for (const it of req.result.items) s[it.status] += 1;
  return s;
}

/**
 * 투약의뢰서로 맡길 수 있는 날 — 오늘부터 아이 처방의 복용 기간 마지막 날까지, 정해진 때에 아직 먹이지 않은 약이 있는 날과 그날 약.
 * 따로 정한 기간 제한은 없고 실제 처방의 복용 기간만 봐요. 오늘 약이 없어도 앞으로 먹을 처방이 있으면 미리 쓸 수 있어요.
 * 나이와 상관없어요(칸 채우기의 suggested는 권장일 뿐). 필요할 때 먹는 약은 정해진 때가 없어 들어가지 않아요.
 * 이미 다른 의뢰서에 들어간 약·1회 용량이 없는 약은 작성 화면에서 날짜별로 다시 걸러요.
 * records는 useRecords() 값({ dosesOn, visitsOf, courseOf })이에요.
 */
export function requestableDays({ dosesOn, visitsOf, courseOf }, childId, today) {
  if (!childId) return [];
  const lastDay = visitsOf(childId).reduce((m, v) => {
    const c = courseOf(v.id);
    if (!c?.days) return m;
    const end = shiftDays(c.start, c.days - 1);
    return end > m ? end : m;
  }, '');
  const days = [];
  for (let day = today; lastDay && day <= lastDay; day = shiftDays(day, 1)) {
    const doses = dosesOn(childId, day);
    if (doses.some((d) => !d.given)) days.push({ day, doses });
  }
  return days;
}

/* ───────────────────────── 공용 조각 ───────────────────────── */

/**
 * 입력 칸 묶음. 기본은 <label>이라 글자를 눌러도 입력 칸으로 가요.
 * 서명처럼 안에 '다시 쓰기' 버튼이 같이 있는 칸은 as="div"로 써요 — <label> 안을 누르면 브라우저가 첫 버튼을 대신 눌러서
 * 획을 그을 때마다 '다시 쓰기'가 눌려 서명이 지워졌어요.
 */
function Field({ label, hint, required, children, as: Tag = 'label' }) {
  return (
    <Tag className="flex min-w-0 flex-col gap-1.5">
      <span className="text-14 font-semibold">{label}{required ? <span className="text-danger"> *</span> : <span className="font-normal text-muted"> (선택)</span>}</span>
      {children}
      {hint && <span className="text-13 text-muted">{hint}</span>}
    </Tag>
  );
}

const CARD = 'rounded-2xl border border-line bg-surface p-5 shadow-lift lg:p-6';

/** 카드 안의 한 묶음 — 둘째 묶음부터 위에 줄을 그어요. */
function Section({ title, step, children, aside, className = '' }) {
  return (
    <section className={`flex min-w-0 flex-col gap-4 [&:not(:first-child)]:mt-6 [&:not(:first-child)]:border-t [&:not(:first-child)]:border-line [&:not(:first-child)]:pt-6 ${className}`}>
      {title && (
        <div className="flex items-center gap-2.5">
          {step && <span className="flex size-7 shrink-0 items-center justify-center rounded-pill bg-brand-soft text-13 font-bold text-brand">{step}</span>}
          <h2 className="min-w-0 flex-1 text-17 font-bold">{title}</h2>
          {aside}
        </div>
      )}
      {children}
    </section>
  );
}

/** 불러오는 중, 실패, 맡길 약 없음처럼 글 한 줄만 있는 카드 */
function MessageCard({ alert, children }) {
  return <div role={alert ? 'alert' : 'status'} className={`${CARD} flex flex-col items-center gap-3 py-8 text-center text-15 text-muted [word-break:keep-all]`}>{children}</div>;
}

/** 두 보기 중 하나를 고르는 탭. options: [[값, 이름]] */
function Segments({ label, value, options, onChange }) {
  return (
    <div role="tablist" aria-label={label} className="flex gap-1 rounded-xl bg-sunk p-1">
      {options.map(([key, text]) => (
        <button key={key} type="button" role="tab" aria-selected={value === key} onClick={() => onChange(key)} className={`inline-flex min-h-11 flex-1 items-center justify-center rounded-lg px-1 text-14 font-semibold ${value === key ? 'bg-surface text-ink shadow-sm' : 'text-muted'}`}>{text}</button>
      ))}
    </div>
  );
}

function Check2({ checked, onChange, children, className = '' }) {
  return (
    <label className={`flex min-h-11 items-start gap-2.5 text-15 ${className}`}>
      <input type="checkbox" className="mt-0.5 size-5 shrink-0 accent-brand" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span className="min-w-0">{children}</span>
    </label>
  );
}

/** 빠진 칸과 실패 안내. boxRef는 버튼을 눌러 안내가 생길 때 보이는 곳까지 옮기는 데 써요(칸을 채우거나 탭을 바꿀 때는 옮기지 않아요). */
function ErrorBox({ title = '아직 채우지 않은 칸이 있어요', messages, boxRef }) {
  if (!messages?.length) return null;
  return (
    <div ref={boxRef} role="alert" className="flex scroll-mb-24 scroll-mt-20 flex-col gap-1 rounded-xl border border-danger/30 bg-danger-soft px-4 py-3 text-14 text-danger">
      <span className="flex items-center gap-1.5 font-semibold"><AlertTriangle size={16} aria-hidden />{title}</span>
      {messages.length === 1 ? <p>{messages[0]}</p> : <ul className="list-disc pl-5">{messages.map((p) => <li key={p}>{p}</li>)}</ul>}
    </div>
  );
}

function StatusBadge({ status, className = '' }) {
  const tone = {
    requested: 'bg-mark text-ink', done: 'bg-brand-soft text-brand', expired: 'bg-sunk text-muted', stopped: 'bg-sunk text-muted',
    given: 'bg-brand-soft text-brand', partial: 'bg-mark text-mark-ink', not: 'bg-danger-soft text-danger',
  }[status];
  const label = { requested: '확인 기다리는 중', done: '확인 완료', expired: '링크 만료', stopped: '공유 중단', ...STATUS_LABEL }[status];
  return <span className={`inline-flex h-6 shrink-0 items-center rounded-pill px-2.5 text-12 font-semibold ${tone} ${className}`}>{label}</span>;
}

/** 손가락·마우스로 그리는 서명. 그린 그림은 PNG data URL로 돌려줘요. */
function SignaturePad({ value, onChange, label = '서명' }) {
  const ref = useRef(null);
  const drawing = useRef(false);
  useLayoutEffect(() => {
    const c = ref.current;
    const ratio = window.devicePixelRatio || 1;
    c.width = c.clientWidth * ratio; c.height = c.clientHeight * ratio;
    const ctx = c.getContext('2d');
    ctx.scale(ratio, ratio); ctx.lineWidth = 2.2; ctx.lineCap = 'round'; ctx.lineJoin = 'round'; ctx.strokeStyle = '#302923';
    if (value) { const img = new Image(); img.onload = () => ctx.drawImage(img, 0, 0, c.clientWidth, c.clientHeight); img.src = value; }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  // 화면 폭이 바뀌어 캔버스 크기가 달라져도 그린 위치가 어긋나지 않게 처음 크기 기준으로 맞춰요.
  const pos = (e) => {
    const c = ref.current; const r = c.getBoundingClientRect(); const ratio = window.devicePixelRatio || 1;
    return [((e.clientX - r.left) * c.width) / ratio / r.width, ((e.clientY - r.top) * c.height) / ratio / r.height];
  };
  // 새 획은 먼저 새 경로로 시작해요. 포인터 잡기(setPointerCapture)가 실패해도(아주 빠른 터치 등) 이전 획과 이어지지 않게요.
  const down = (e) => {
    const ctx = ref.current.getContext('2d'); ctx.beginPath(); ctx.moveTo(...pos(e));
    drawing.current = true;
    try { ref.current.setPointerCapture?.(e.pointerId); } catch { /* 캔버스 밖으로 나가면 획만 끝나요 */ }
  };
  const move = (e) => { if (!drawing.current) return; const ctx = ref.current.getContext('2d'); ctx.lineTo(...pos(e)); ctx.stroke(); };
  const up = () => { if (!drawing.current) return; drawing.current = false; onChange(ref.current.toDataURL('image/png')); };
  const clear = () => { const c = ref.current; c.getContext('2d').clearRect(0, 0, c.width, c.height); onChange(''); };
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <canvas
        ref={ref}
        aria-label={`${label} 칸. 손가락이나 마우스로 서명해 주세요`}
        onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerLeave={up} onPointerCancel={up}
        className="h-32 w-full touch-none rounded-lg border border-dashed border-edge bg-paper"
      />
      <div className="flex items-center justify-between text-13 text-muted">
        <span className="inline-flex items-center gap-1"><PenLine size={14} aria-hidden />{value ? '서명했어요' : '이 칸에 서명해 주세요'}</span>
        <button type="button" onClick={clear} className="inline-flex min-h-11 items-center gap-1 px-2 font-semibold text-ink hover:underline"><RotateCcw size={14} aria-hidden />다시 쓰기</button>
      </div>
    </div>
  );
}

/* ───────────────────────── 문서: 출력용(A4) · 온라인 공유용 ───────────────────────── */

/** 의뢰 항목을 처방별로 묶어요. 같은 약이 여러 시간대에 있으면 한 줄로 모아요. */
function groupItems(items) {
  const byRx = new Map();
  for (const it of items) {
    if (!byRx.has(it.rx.visitId)) byRx.set(it.rx.visitId, { rx: it.rx, meds: new Map() });
    const meds = byRx.get(it.rx.visitId).meds;
    if (!meds.has(it.name)) meds.set(it.name, { ...it, slots: [] });
    meds.get(it.name).slots.push({ slot: it.slot, time: it.time, key: it.key });
  }
  return [...byRx.values()].map((g) => ({ rx: g.rx, meds: [...g.meds.values()] }));
}

function A4Doc({ req }) {
  const groups = groupItems(req.items);
  const meds = groups.flatMap((g) => g.meds.map((m) => ({ ...m, rx: g.rx })));
  const result = req.result;
  const resultOf = (key) => result?.items.find((x) => x.key === key);
  const p = dateParts(req.date);
  const th = 'border border-black/70 bg-[#f3f3f3] px-2 py-1.5 text-left font-semibold';
  const td = 'border border-black/70 px-2 py-1.5 align-top';
  const at = result?.at ? new Date(result.at) : null;
  return (
    <article
      aria-label="투약의뢰서 및 투약확인서 (A4)"
      style={{ width: 794, minHeight: 1123, fontFamily: "'IBM Plex Sans KR', sans-serif" }}
      className="print-area flex flex-col bg-white px-[56px] py-[48px] text-[12px] leading-[1.5] text-black"
    >
      <h1 className="text-center text-[22px] font-bold tracking-[0.2em]">투약의뢰서</h1>
      <p className="mb-3 text-center text-[11px] text-black/60">(보호자 작성)</p>
      <table className="w-full border-collapse">
        <tbody>
          <tr><th className={`${th} w-[90px]`}>아동명</th><td className={td}>{req.childName}</td><th className={`${th} w-[90px]`}>어린이집, 반</th><td className={td}>{[req.daycare, req.klass].filter(Boolean).join(' ') || ' '}</td></tr>
          <tr><th className={th}>증상</th><td className={td} colSpan={3}>{req.symptom}</td></tr>
          <tr><th className={th}>투약 날짜</th><td className={td} colSpan={3}>{p.year}년 {p.month}월 {p.day}일 ({p.weekday})</td></tr>
        </tbody>
      </table>
      <table className="mt-2 w-full border-collapse">
        <thead><tr>{['처방', '약품명', '약 종류', '1회 용량', '횟수, 시각', '투약 방법', '보관 방법'].map((h) => <th key={h} className={th}>{h}</th>)}</tr></thead>
        <tbody>
          {meds.map((m, i) => (
            <tr key={`${m.rx.visitId}${m.name}`}>
              {(i === 0 || meds[i - 1].rx.visitId !== m.rx.visitId) && (
                <td className={`${td} w-[92px] text-[11px]`} rowSpan={meds.filter((x) => x.rx.visitId === m.rx.visitId).length}>
                  {m.rx.hospital ?? ''}<br />{m.rx.start ? `${dateParts(m.rx.start).month}/${dateParts(m.rx.start).day} ` : ''}{DOC_NAME[m.rx.sourceType] ?? ''}
                </td>
              )}
              <td className={`${td} break-all`}>{m.name}</td><td className={td}>{m.kind}</td><td className={td}>{m.amount}</td>
              <td className={td}>하루 {m.slots.length}회<br /><span className="text-[11px]">({m.slots.map((s) => `${s.slot} ${s.time}`).join(', ')})</span></td>
              <td className={td}>{m.method}</td><td className={td}>{m.storage}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <table className="mt-2 w-full border-collapse">
        <tbody>
          <tr><th className={`${th} w-[90px]`}>알레르기</th><td className={td}>{req.allergy || '보호자가 적지 않음'}</td></tr>
          <tr><th className={th}>전달사항</th><td className={`${td} h-[40px]`}>{req.note}</td></tr>
        </tbody>
      </table>
      <p className="mt-3 text-center">본인은 자녀의 투약을 어린이집에 의뢰하며, 투약으로 인한 책임은 의뢰자에게 있습니다.</p>
      <div className="mt-2 flex items-end justify-end gap-6">
        <span>{p.year}년 {p.month}월 {p.day}일</span>
        <span>의뢰자(보호자) <b className="font-semibold">{req.guardian}</b>, {req.phone}</span>
        <span className="relative inline-flex h-[48px] w-[110px] items-end border-b border-black/70">
          <span className="absolute -top-0.5 left-0 text-[10px] text-black/50">(서명)</span>
          {req.sign && <img src={req.sign} alt="보호자 서명" className="h-full w-full object-contain" />}
        </span>
      </div>

      <div className="my-5 flex items-center gap-2 text-[10px] text-black/50"><span className="flex-1 border-t border-dashed border-black/40" />자르는 선<span className="flex-1 border-t border-dashed border-black/40" /></div>

      <h1 className="text-center text-[22px] font-bold tracking-[0.2em]">투약확인서</h1>
      <p className="mb-3 text-center text-[11px] text-black/60">(교사 작성)</p>
      <table className="w-full border-collapse">
        <tbody>
          <tr><th className={`${th} w-[90px]`}>아동명</th><td className={td}>{req.childName}</td><th className={`${th} w-[90px]`}>투약 날짜</th><td className={td}>{p.year}년 {p.month}월 {p.day}일</td></tr>
        </tbody>
      </table>
      <table className="mt-2 w-full border-collapse">
        <thead><tr>{['약품명(시간대)', '결과', '투약 시간', '투약 용량', '미투약 사유, 특이사항'].map((h) => <th key={h} className={th}>{h}</th>)}</tr></thead>
        <tbody>
          {req.items.map((it) => {
            const r = resultOf(it.key);
            return (
              <tr key={it.key}>
                <td className={`${td} break-all`}>{it.name} <span className="text-[11px] text-black/60">({it.slot})</span></td>
                <td className={`${td} w-[64px]`}>{r ? STATUS_LABEL[r.status] : ''}</td>
                <td className={`${td} w-[80px]`}>{r?.time || (r ? '—' : <>&nbsp;&nbsp;&nbsp;시&nbsp;&nbsp;&nbsp;분</>)}</td>
                <td className={`${td} w-[80px]`}>{r?.amount || (r ? '—' : '')}</td>
                <td className={td}>{r?.reason ?? ''}</td>
              </tr>
            );
          })}
          <tr><th className={th}>특이사항</th><td className={`${td} h-[36px]`} colSpan={4}>{result?.note ?? ''}</td></tr>
        </tbody>
      </table>
      <p className="mt-3 text-center">본 어린이집은 의뢰하신 내용대로 투약하였음을 알려드립니다.</p>
      <div className="mt-2 flex items-end justify-end gap-6">
        <span>{at ? `${at.getFullYear()}년 ${at.getMonth() + 1}월 ${at.getDate()}일` : <>&nbsp;&nbsp;&nbsp;&nbsp;년&nbsp;&nbsp;&nbsp;&nbsp;월&nbsp;&nbsp;&nbsp;&nbsp;일</>}</span>
        <span>{req.daycare || '어린이집'} 투약자(교사) <b className="font-semibold">{result?.teacher ?? ''}</b></span>
        <span className="relative inline-flex h-[44px] w-[110px] items-end border-b border-black/70">
          <span className="absolute -top-0.5 left-0 text-[10px] text-black/50">(서명)</span>
          {result?.sign && <img src={result.sign} alt="교사 서명" className="h-full w-full object-contain" />}
        </span>
      </div>
      <p className="mt-auto pt-4 text-[9.5px] text-black/45">PillyMate로 작성했어요. 2026년도 보육사업안내 서식 Ⅱ-4(투약의뢰서 및 투약확인서) 구성을 참고했어요. 약 정보는 보호자가 앱에 확인한 처방 기준이에요.</p>
    </article>
  );
}

const PDF_NOTICE = {
  tap: "PDF를 만들었어요. 'PDF 저장'을 한 번 더 눌러 주세요.",
  downloaded: "PDF를 내려받고 있어요. 휴대폰의 '다운로드' 폴더를 확인해 주세요.",
  failed: 'PDF를 만들지 못했어요. 잠시 후 다시 눌러 주세요.',
};

/** 휴대폰의 'PDF 저장' — 한 번 만든 파일은 문서가 바뀌기 전까지 다시 써요. */
function usePdfSave(wrap, req) {
  const made = useRef(null); // { key, file }
  const busyRef = useRef(false); // 빠르게 두 번 눌러도 한 번만 만들어요
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const save = async () => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true); setNotice('');
    try {
      // 보내기 전 미리보기는 그릴 때마다 req를 새로 만들어서, 객체가 아니라 내용으로 견줘요.
      const key = JSON.stringify(req);
      if (made.current?.key !== key) {
        const name = `투약의뢰서_${req.childName}_${req.date}.pdf`.replace(/[\\/:*?"<>|\s]+/g, '_');
        made.current = { key, file: await pageToPdf(wrap.current.querySelector('.print-area'), name) };
      }
      setNotice(PDF_NOTICE[await savePdf(made.current.file)] ?? '');
    } catch {
      setNotice(PDF_NOTICE.failed);
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  };
  return { save, busy, notice };
}

/** A4 문서 보기 — 화면 폭에 맞춤 / 실제 크기, 확대·축소. 'PDF 저장과 인쇄'는 PC에서 브라우저 인쇄 창(PDF로 저장)을 열고, 휴대폰에서는 PDF 파일을 바로 만들어요. */
function A4Viewer({ req }) {
  const wrap = useRef(null);
  const [fit, setFit] = useState(1);
  const [zoom, setZoom] = useState(null); // null = 화면에 맞춤
  const phone = isPhone();
  const pdf = usePdfSave(wrap, req);
  useLayoutEffect(() => {
    const el = wrap.current;
    const page = el.querySelector('.print-area');
    // 인쇄할 때는 감싼 영역이 없어져 폭이 0이 돼요. 그때는 화면 맞춤 비율을 그대로 둬요.
    const update = () => { if (el.clientWidth > 2) setFit(Math.min(1, (el.clientWidth - 2) / 794)); };
    // 화면의 확대 비율과 상관없이, 약이 많아 한 장을 넘을 때만 줄여요.
    const fitPage = () => page.style.setProperty('--print-scale', Math.min(1, 794 / page.scrollWidth, 1123 / page.scrollHeight));
    update();
    const ro = new ResizeObserver(update); ro.observe(el);
    window.addEventListener('beforeprint', fitPage);
    return () => {
      ro.disconnect();
      window.removeEventListener('beforeprint', fitPage);
    };
  }, []);
  const scale = zoom ?? fit;
  const step = (d) => setZoom((z) => Math.min(1.6, Math.max(fit, Math.round(((z ?? fit) + d) * 10) / 10)));
  const btn = 'inline-flex h-10 min-w-10 items-center justify-center gap-1 rounded-lg border border-line bg-surface px-2.5 text-13 font-semibold hover:bg-paper disabled:opacity-40';
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <div className="flex flex-wrap items-center gap-1.5" role="toolbar" aria-label="문서 확대">
        <button type="button" className={btn} onClick={() => step(-0.2)} disabled={scale <= fit} aria-label="축소"><Minus size={16} /></button>
        <span className="w-14 text-center text-13 tabular-nums text-muted">{Math.round(scale * 100)}%</span>
        <button type="button" className={btn} onClick={() => step(0.2)} disabled={scale >= 1.6} aria-label="확대"><Plus size={16} /></button>
        <button type="button" className={btn} onClick={() => setZoom(null)} aria-pressed={zoom === null}><Maximize2 size={15} aria-hidden />맞춤</button>
        <button type="button" className={btn} onClick={() => setZoom(1)} aria-pressed={zoom === 1}>실제 크기</button>
        {phone ? (
          <button type="button" className={`${btn} ml-auto`} onClick={pdf.save} disabled={pdf.busy}><FileText size={15} aria-hidden />{pdf.busy ? 'PDF 만드는 중…' : 'PDF 저장'}</button>
        ) : (
          <button type="button" className={`${btn} ml-auto`} onClick={() => window.print()}><Printer size={15} aria-hidden />PDF 저장과 인쇄</button>
        )}
      </div>
      <p role="status" className="text-14 font-medium text-brand empty:hidden">{pdf.notice}</p>
      {/* 긴 목록이 인쇄 장수를 늘리지 않게 빼고, 문서를 감싼 스크롤·확대 영역도 인쇄할 때는 없애요. */}
      <style>{`
        @media print {
          @page { size: A4; margin: 0 }
          body *:not(:has(.print-area), .print-area, .print-area *) { display: none !important }
          body :has(.print-area) { display: contents !important }
          .print-area {
            position: fixed; top: 0; left: 0;
            transform-origin: top left;
            transform: scale(var(--print-scale, 1));
          }
        }
      `}</style>
      <div ref={wrap} className="max-h-[75vh] min-w-0 overflow-auto overscroll-contain rounded-xl border border-line bg-sunk shadow-lift">
        <div style={{ width: 794 * scale, height: 1123 * scale }} className="relative">
          <div style={{ transform: `scale(${scale})`, transformOrigin: 'top left' }} className="absolute left-0 top-0 shadow-raised">
            <A4Doc req={req} />
          </div>
        </div>
      </div>
      <p className="text-13 text-muted">{scale < 0.6 ? "글자가 작으면 '확대'나 '실제 크기'를 누르고 옆으로 밀어 보세요. " : ''}{phone ? "'PDF 저장'을 누르면 A4 한 장으로 저장하거나 보낼 수 있어요." : "PDF는 인쇄 창에서 'PDF로 저장'을 고르면 돼요."}</p>
    </div>
  );
}

const PILL = 'self-start rounded-pill bg-brand-soft px-3 py-1 text-13 font-semibold text-brand';

/**
 * 온라인 공유용 — 휴대폰에서 바로 읽는 카드. 결과가 있으면 약마다 결과를 함께 보여요.
 * part: 'all' · 'request'(보호자가 쓴 의뢰서만) · 'result'(교사가 쓴 확인서만). 교사가 결과를 보낸 뒤의 두 탭이 나눠 써요.
 */
function OnlineView({ req, columns, part = 'all' }) {
  const groups = groupItems(req.items);
  const showRequest = part !== 'result';
  const result = part === 'request' ? null : req.result;
  const resultOf = (key) => result?.items.find((x) => x.key === key);
  const facts = [
    ['투약 날짜', fullDate(req.date)],
    ['어린이집', [req.daycare, req.klass].filter(Boolean).join(', ') || '—'],
    ...(showRequest ? [['증상', req.symptom], ['알레르기', req.allergy || '보호자가 적지 않음', req.allergy && 'font-semibold text-danger'], req.note && ['전달사항', req.note]] : []),
  ].filter(Boolean);
  return (
    <div className={CARD}>
      <Section>
        <div className="flex items-center gap-2">
          <h3 className="min-w-0 flex-1 text-17 font-bold">{req.childName}의 {showRequest ? '투약의뢰서' : '투약확인서'}</h3>
          {part !== 'request' && <StatusBadge status={req.status === 'requested' && req.shareActive === false ? 'stopped' : req.status} />}
        </div>
        <dl className="grid grid-cols-[72px_1fr] gap-x-3 gap-y-2 text-14">
          {facts.map(([k, v, cls]) => <Fragment key={k}><dt className="text-muted">{k}</dt><dd className={`min-w-0 break-words ${cls || ''}`}>{v}</dd></Fragment>)}
        </dl>
      </Section>
      {groups.map((g) => (
        <Section key={g.rx.visitId}>
          <p className={PILL}>{rxLabel(g.rx)}</p>
          <ul className={columns && g.meds.length > 1 ? 'grid grid-cols-2 gap-x-6 gap-y-5 [overflow-wrap:anywhere]' : 'flex flex-col gap-5'}>
            {g.meds.map((m) => (
              <li key={m.name} className="flex min-w-0 flex-col gap-2">
                <p className="break-all text-16 font-bold">{m.name}</p>
                {showRequest && (
                  <dl className="grid grid-cols-[72px_1fr] gap-x-3 gap-y-1 text-14">
                    {[['약 종류', m.kind], ['1회 용량', m.amount], ['투약 방법', m.method], ['보관', m.storage]].map(([k, v]) => (
                      <Fragment key={k}><dt className="text-muted">{k}</dt><dd className={`min-w-0 break-words ${v === NEED ? 'font-semibold text-warn' : ''}`}>{v}</dd></Fragment>
                    ))}
                  </dl>
                )}
                <ul className="flex flex-col gap-1.5">
                  {m.slots.map((s) => {
                    const r = resultOf(s.key);
                    return (
                      <li key={s.key} className="flex flex-wrap items-center gap-2 rounded-lg bg-paper px-3 py-2 text-14">
                        <Clock size={15} className="text-muted" aria-hidden />
                        <span className="font-semibold">{s.slot} {s.time}</span>
                        {r ? (
                          <>
                            <StatusBadge status={r.status} />
                            {(r.time || r.amount) && <span className="text-muted">{[r.time && `${r.time}에`, r.amount].filter(Boolean).join(' ')}</span>}
                            {r.reason && <span className="w-full text-13 text-muted">사유, 메모: {r.reason}</span>}
                          </>
                        ) : part !== 'request' && <span className="text-muted">확인 전</span>}
                      </li>
                    );
                  })}
                </ul>
              </li>
            ))}
          </ul>
        </Section>
      ))}
      <Section className="!flex-row flex-wrap items-center !gap-x-4 !gap-y-1 text-14">
        {showRequest && <span><span className="text-muted">의뢰자</span> {req.guardian}, {req.phone}</span>}
        {result && <span><span className="text-muted">투약자(교사)</span> {result.teacher}</span>}
        {result?.note && <span className="w-full break-words"><span className="text-muted">교사 특이사항</span> {result.note}</span>}
      </Section>
    </div>
  );
}

function DocTabs({ req, defaultTab = 'print', columns = false, part }) {
  const [tab, setTab] = useState(defaultTab);
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <Segments label="문서 형식" value={tab} onChange={setTab} options={[['print', '출력용(A4)'], ['online', '온라인 공유용']]} />
      {tab === 'print' ? <A4Viewer req={req} /> : <OnlineView req={req} columns={columns} part={part} />}
    </div>
  );
}

// 글자가 한 줄에 다 들어가는 만큼 나란히 놓고, 안 들어가면 다음 줄로 내려요.
const SHARE_BUTTON = 'h-11 flex-1 whitespace-nowrap !px-3';

/**
 * 공유 중단 버튼과 확인 창. 지금 링크만 막고 의뢰서·받은 결과는 그대로 둬요.
 * 확인 창에서 빠르게 두 번 눌러도 한 번만 보내요.
 */
function StopShareButton({ requestId, onStopped, onError }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  const stop = async () => {
    if (busyRef.current) return;
    busyRef.current = true;
    setAsking(false); setBusy(true);
    try {
      await stopMedicationRequestShare(requestId);
      onStopped();
    } catch (e) {
      onError(e.message);
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  };
  return (
    <>
      <Button variant="secondary" onClick={() => setAsking(true)} disabled={busy} className={SHARE_BUTTON}><Minus size={16} className="mr-1.5" aria-hidden />공유 중단</Button>
      <AlertDialog
        onClose={() => setAsking(false)}
        open={asking}
        title="공유를 멈출까요?"
        description="선생님께 보낸 링크가 바로 열리지 않아요. 의뢰서와 받은 결과는 그대로 남아요."
      >
        <DialogActions>
          <Button className="w-full" onClick={stop}>공유 멈추기</Button>
          <Button variant="secondary" className="w-full" onClick={() => setAsking(false)}>취소</Button>
        </DialogActions>
      </AlertDialog>
    </>
  );
}

/**
 * 의뢰서 지우기 버튼과 확인 창. 선생님 결과를 받기 전에만 보여요(받은 뒤에는 서버도 409).
 * 지우는 사이에 결과가 오면 지우지 않고, 서버가 준 이유를 확인 창에 보여요.
 */
function DeleteRequestButton({ req, onDeleted }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const busyRef = useRef(false);
  const close = () => { setAsking(false); setError(''); };
  const remove = async () => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true); setError('');
    try {
      await deleteMedicationRequest(req.id);
      onDeleted();
    } catch (e) {
      setError(e.message);
      busyRef.current = false;
      setBusy(false);
    }
  };
  return (
    <div className="flex justify-end print:hidden">
      <button
        type="button"
        onClick={() => setAsking(true)}
        className="flex min-h-11 items-center gap-1 rounded-md px-1 text-14 font-medium text-muted hover:text-danger"
      >
        <Trash2 size={16} aria-hidden />이 의뢰서 지우기
      </button>
      <AlertDialog
        onClose={close}
        closeDisabled={busy}
        open={asking}
        title="이 투약의뢰서를 지울까요?"
        description={`${req.childName}, ${shortDate(req.date)} 의뢰서예요. 지우면 되돌릴 수 없고, 선생님께 보낸 링크도 바로 열리지 않아요.`}
      >
        {error && <p role="alert" className="text-13 text-danger">{error}</p>}
        <DialogActions>
          <Button variant="danger" className="w-full" onClick={remove} disabled={busy}>{busy ? '지우는 중…' : '지우기'}</Button>
          <Button variant="secondary" className="w-full" onClick={close} disabled={busy}>취소</Button>
        </DialogActions>
      </AlertDialog>
    </div>
  );
}

/**
 * 공유 링크 — 복사·공유·공유 중단. 토큰 원문은 만들 때 한 번만 받아요(서버는 해시만 저장).
 * 새로고침 뒤에는 이전 링크를 다시 보여 줄 수 없어서, 필요하면 새로 만들어요(이전 링크는 막혀요).
 */
function ShareLink({ requestId, token: initialToken, expiresAt: initialExpires, active: initialActive = true, onActiveChange }) {
  const navigate = useNavigate();
  const [token, setToken] = useState(initialToken ?? null);
  const [active, setActive] = useState(initialActive);
  const [expiresAt, setExpiresAt] = useState(initialExpires ?? null);
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false); // 새 링크 확인 창
  const renewingRef = useRef(false); // 확인 창에서 빠르게 두 번 눌러도 링크는 한 번만 만들어요
  const url = token ? shareUrlOf(token) : '';
  useUnsaved('선생님께 보낼 공유 링크', Boolean(token) && !isPast(expiresAt));
  // 링크 마감(투약일 다음 날 23:59)은 새 링크를 만들어도 늘지 않아요 → 지나면 새 링크를 만들 수 없어요(서버도 409).
  const closed = !token && isPast(expiresAt);
  const renew = async () => {
    if (renewingRef.current) return;
    renewingRef.current = true;
    setAsking(false);
    setBusy(true); setNotice('');
    try {
      const r = await renewMedicationRequestShare(requestId);
      setToken(r.share_token); setExpiresAt(r.share_expires_at); setActive(true); onActiveChange?.(true);
      setNotice('새 링크를 만들었어요. 이전 링크는 더 이상 열리지 않아요.');
    } catch (e) {
      setNotice(e.message);
    } finally {
      renewingRef.current = false;
      setBusy(false);
    }
  };
  const copy = async () => {
    try { await navigator.clipboard.writeText(url); setNotice('링크를 복사했어요.'); } catch { setNotice('복사하지 못했어요. 주소를 길게 눌러 복사해 주세요.'); }
  };
  const share = async () => {
    try { await navigator.share({ title: '투약의뢰서', url }); } catch { /* 취소 */ }
  };
  const expires = expiresAt ? dateTime(expiresAt) : null;
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <div className="flex min-w-0 items-start gap-3">
        <Link2 size={20} className="mt-0.5 shrink-0 text-brand" aria-hidden />
        <span className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className="text-15 font-semibold">온라인 공유 링크</span>
          {url ? <span className="break-all text-13 text-muted">{url}</span>
            : closed ? <span className="text-13 text-muted">링크 사용 기간이 지나 새 링크를 만들 수 없어요.</span>
              : !active ? <span className="text-13 text-muted">공유를 멈췄어요. 이전 링크는 열리지 않아요. 다시 보내려면 새 링크를 만들어 주세요.</span>
                : <span className="text-13 text-muted">보안을 위해 링크는 만들 때 한 번만 보여 드려요. 다시 보내려면 새 링크를 만들어 주세요.</span>}
          {url && expires && <span className="text-13 text-muted">{expires}까지 열 수 있어요. 링크가 있으면 누구나 이 의뢰서를 볼 수 있어요</span>}
        </span>
      </div>
      <div className="flex flex-wrap gap-2">
        {url ? (
          <>
            <Button variant="secondary" onClick={copy} className={SHARE_BUTTON}><Copy size={16} className="mr-1.5" aria-hidden />링크 복사</Button>
            {typeof navigator !== 'undefined' && navigator.share && <Button variant="secondary" onClick={share} className={SHARE_BUTTON}><Share2 size={16} className="mr-1.5" aria-hidden />공유하기</Button>}
            <Button variant="secondary" onClick={() => navigate(sharePathOf(token))} className={SHARE_BUTTON}><Eye size={16} className="mr-1.5" aria-hidden />선생님 화면 보기</Button>
          </>
        ) : !closed && (
          <Button variant="secondary" onClick={() => setAsking(true)} disabled={busy} className={SHARE_BUTTON}><Link2 size={16} className="mr-1.5" aria-hidden />새 공유 링크 만들기</Button>
        )}
        {active && !isPast(expiresAt) && (
          <StopShareButton
            requestId={requestId}
            onStopped={() => { setToken(null); setActive(false); onActiveChange?.(false); setNotice('공유를 멈췄어요. 이전 링크는 더 이상 열리지 않아요.'); }}
            onError={setNotice}
          />
        )}
      </div>
      {notice && <p role="status" className="text-13 text-muted">{notice}</p>}
      <AlertDialog
        onClose={() => setAsking(false)}
        open={asking}
        title="새 공유 링크를 만들까요?"
        description="새 링크를 만들면 선생님께 이미 보낸 링크는 바로 열리지 않아요. 새 링크를 선생님께 다시 보내 주세요."
      >
        <DialogActions>
          <Button className="w-full" onClick={renew}>새 링크 만들기</Button>
          <Button variant="secondary" className="w-full" onClick={() => setAsking(false)}>취소</Button>
        </DialogActions>
      </AlertDialog>
    </div>
  );
}

/* ───────────────────────── 1) 보호자: 투약의뢰서 작성 ───────────────────────── */

const DAYCARE_PATH = '/history?tab=daycare';

/** 보호자 화면 틀 — 올리브 머리에 제목과 한 줄 설명, 그 아래 본문 */
function RequestShell({ title, sub, onBack, children, ...shell }) {
  return (
    <AppShell
      tab="history"
      width="reading"
      hero={<PageHero title={title} onBack={onBack} className="!gap-1">{sub && <p className="text-14 text-on-brand/85">{sub}</p>}</PageHero>}
      {...shell}
    >
      <Body className="!gap-4 !pt-0">{children}</Body>
    </AppShell>
  );
}

export function MedicationRequestScreen(props) {
  const navigate = useNavigate();
  const { child } = useSelectedChild();
  // 투약의뢰서는 주보호자만 써요. 주소로 바로 들어와도 화면을 열지 않아요(서버도 부보호자에게 404).
  if (child?.role === 'CAREGIVER') {
    return (
      <RequestShell title="투약의뢰서" onTab={props.onTab} onBack={() => navigate(DAYCARE_PATH)}>
        <MessageCard alert>투약의뢰서는 주보호자만 만들고 공유할 수 있어요.</MessageCard>
      </RequestShell>
    );
  }
  // 작성 중에 아이를 바꾸면 고른 약·적은 내용이 다른 아이 의뢰서로 넘어가지 않게 처음부터 다시 그려요.
  return <MedicationRequestForm key={child?.id ?? 'none'} {...props} />;
}

function MedicationRequestForm({ go, onTab }) {
  const navigate = useNavigate();
  const { child } = useSelectedChild();
  const records = useRecords();
  const { dosesOn, alarmTimeOf, serverLoaded, serverError, reloadServer } = records;
  const today = useToday();
  const childId = child?.id;

  // 오늘 이후 정해진 때에 아직 안 먹인 약이 있는 날 — 오늘 약을 다 먹였어도 다른 날 맡길 약이 있으면 쓸 수 있어요.
  const plan = requestableDays(records, childId, today);
  const courses = [...new Map(plan.flatMap((p) => p.doses).map((d) => [d.course.id, d.course])).values()];
  const firstDay = plan[0]?.day ?? today;
  const lastDay = plan.at(-1)?.day ?? today;

  const [date, setDate] = useState(firstDay);
  // 새로고침 직후에는 처방이 늦게 와요. 보호자가 날짜를 고르기 전이면 맡길 약이 있는 첫날로 맞춰요.
  const dateTouched = useRef(false);
  useEffect(() => {
    if (!dateTouched.current && plan.length && !plan.some((p) => p.day === date)) setDate(firstDay);
  }, [firstDay, plan.length]); // eslint-disable-line react-hooks/exhaustive-deps
  const childAllergy = (child?.allergies ?? []).filter((x) => x !== '없음').join(', ');
  const [form, setForm] = useState({ daycare: '', klass: '', symptom: '', allergy: childAllergy, note: '', guardian: '', phone: '', sign: '' });
  const allergyTouched = useRef(false);
  const autoFilled = useRef({}); // 서버 값으로 채운 칸 — 이 값과 다를 때만 보호자가 적은 내용으로 봐요
  const touched = useRef(new Set()); // 보호자가 직접 고친 칸 — 서버 값으로 덮어쓰지 않아요
  const set = (k) => (e) => {
    if (k === 'allergy') allergyTouched.current = true;
    touched.current.add(k);
    setForm((f) => ({ ...f, [k]: typeof e === 'string' ? e : e.target.value }));
  };
  // 새로고침 직후에는 아이 정보가 늦게 와요. 보호자가 고치기 전이면 도착한 알레르기로 채워요.
  useEffect(() => { if (!allergyTouched.current) setForm((f) => ({ ...f, allergy: childAllergy })); }, [childAllergy]);

  const [chosen, setChosen] = useState({}); // { 시간대: [약 이름] } — 고른 시간대만 키가 있어요
  const [times, setTimes] = useState({});
  const [timesOk, setTimesOk] = useState(false);
  const [finalOk, setFinalOk] = useState(false);
  const [mode, setMode] = useState('edit'); // edit | doc
  const [tried, setTried] = useState(0); // 빠진 칸이 있는 채로 누른 횟수 — 누를 때마다 안내가 다시 보이게 해요
  const [sending, setSending] = useState(false);
  const sendingRef = useRef(false); // 빠르게 두 번 눌러도 한 번만 보내요(상태는 다음 그리기에서야 바뀌어요)
  const [sendError, setSendError] = useState('');
  const problemsRef = useReveal(tried);
  const sendErrorRef = useReveal(sendError);

  // 처방 상세(약 번호·제형·용법·투약 경로) — 미리보기 문서와 약 번호 찾기에 써요.
  const [details, setDetails] = useState({});
  const rxIds = courses.map((c) => String(c.visitId).replace(/^rx/, '')).filter((id) => /^\d+$/.test(id)).join(',');
  useEffect(() => {
    let alive = true;
    Promise.all(rxIds.split(',').filter(Boolean).map((id) => fetchPrescriptionDetail(id).then((d) => [id, d]).catch(() => [id, null])))
      .then((list) => alive && setDetails(Object.fromEntries(list)));
    return () => { alive = false; };
  }, [rxIds]);

  // 투약의뢰서 칸 채우기 — 처방마다 약 종류·1회 용량·보관 방법, 지난 의뢰서의 어린이집·반 이름, 보호자 이름·연락처
  const [prefill, setPrefill] = useState({});
  useEffect(() => {
    let alive = true;
    Promise.all(rxIds.split(',').filter(Boolean).map((id) => fetchMedicationRequestForm(id, date).then((d) => [id, d]).catch(() => [id, null])))
      .then((list) => alive && setPrefill(Object.fromEntries(list)));
    return () => { alive = false; };
  }, [rxIds, date]);
  const firstForm = Object.values(prefill).find(Boolean);
  useEffect(() => {
    if (!firstForm) return;
    const phone = (firstForm.guardian.phone_number ?? '').replace(/^(01\d)(\d{3,4})(\d{4})$/, '$1-$2-$3');
    const fill = { daycare: firstForm.child.daycare_name ?? '', klass: firstForm.child.daycare_class ?? '', guardian: firstForm.guardian.name ?? '', phone };
    for (const [k, v] of Object.entries(fill)) if (v) autoFilled.current[k] = v;
    setForm((f) => {
      const next = { ...f };
      for (const [k, v] of Object.entries(fill)) if (!touched.current.has(k) && !f[k] && v) next[k] = v;
      return next;
    });
  }, [firstForm]);

  useEffect(() => { setChosen({}); setTimesOk(false); }, [date]);

  // 같은 날 이미 보낸 의뢰서에 들어 있는 약·먹는 때 — 서버도 409로 막아요. 끝까지 쓰고 서명한 뒤에야 막히지 않게 미리 빼요.
  const [requestedKeys, setRequestedKeys] = useState(() => new Set());
  useEffect(() => {
    let alive = true;
    setRequestedKeys(new Set());
    if (!childId) return undefined;
    // 그날 것만 받아요 — 목록 20개 제한과 상관없이 같은 날 의뢰서를 모두 봐요.
    fetchMedicationRequests(childId, { date, limit: 50 })
      .then((list) => Promise.all(list.map((r) => fetchMedicationRequest(r.request_id))))
      // 서버와 같은 기준: 같은 아이·날짜·약 번호·먹는 때 (처방이 지워져 약 번호가 없는 줄은 지금 약과 겹칠 수 없어요)
      .then((sent) => alive && setRequestedKeys(new Set(sent.flatMap((r) => r.items.filter((it) => it.medication_id != null).map((it) => `${it.medication_id}|${it.slot}`)))))
      .catch(() => {}); // 못 받으면 서버가 보낼 때 한 번 더 막아요
    return () => { alive = false; };
  }, [childId, date]);
  const isRequested = (dose) => {
    const id = dose.medicationId ?? detailMed(dose)?.medication_id;
    return id != null && requestedKeys.has(`${id}|${dose.slot}`);
  };
  const timeOf = (slot) => times[slot] ?? hhmm(alarmTimeOf(bySlot.find((g) => g.slot === slot)?.all[0]?.course.visitId, slot));
  const toggleSlot = (g) => {
    setChosen((c) => { const n = { ...c }; if (n[g.slot]) delete n[g.slot]; else n[g.slot] = g.todo.map((d) => d.name); return n; });
    setTimesOk(false);
  };
  const toggleMed = (slot, name) => {
    setChosen((c) => { const list = c[slot] ?? []; return { ...c, [slot]: list.includes(name) ? list.filter((x) => x !== name) : [...list, name] }; });
  };

  const written = Object.entries(form).some(([k, v]) => v.trim() !== (k === 'allergy' ? childAllergy : autoFilled.current[k] ?? '').trim());
  useUnsaved('작성 중인 투약의뢰서', written || Object.keys(chosen).length > 0 || Object.keys(times).length > 0);

  const detailMed = (dose) => {
    const detail = details[String(dose.course.visitId).replace(/^rx/, '')];
    return detail?.medications?.find((x) => x.medication_id === dose.medicationId) ?? detail?.medications?.find((x) => x.name === dose.name) ?? null;
  };
  // 보내기 전 미리보기용 — 보낸 뒤에는 서버가 같은 규칙으로 처방에서 다시 찾아 남긴 값을 보여 줘요.
  const medInfo = (dose) => {
    const m = detailMed(dose);
    const medicationId = m?.medication_id ?? dose.medicationId ?? null;
    const f = prefill[String(dose.course.visitId).replace(/^rx/, '')]?.medications?.find((x) => x.medication_id === medicationId);
    // 외용·기타인데 바르는 약 이름이 아니면(주사약·흡입약 등) '바르는 약'이라고 하지 않아요 (서버 method_text와 같은 규칙)
    const notApplied = m?.route === 'EXTERNAL' && m?.dosage_form === 'ETC' && careKind(m) !== 'apply';
    const route = notApplied ? '먹지 않는 약' : { ORAL: '먹는 약', EXTERNAL: '바르는 약' }[m?.route];
    const method = withCommas([route, (m?.usage ?? '').trim()].filter(Boolean).join(', '));
    return {
      medicationId,
      kind: f?.form_label ?? NEED,
      amount: f?.dose_text ?? NEED,
      method: method || NEED,
      storage: f?.storage ?? NEED,
    };
  };

  // 1회 용량·투약 방법이 처방에 없는 약은 넣지 않아요(서버도 막아요). 처방 상세·칸 채우기를 받기 전에는 판단하지 않아요.
  const missingInfo = (dose) => {
    const rxId = String(dose.course.visitId).replace(/^rx/, '');
    if (!details[rxId] || !prefill[rxId]) return null;
    const info = medInfo(dose);
    return info.amount === NEED ? '1회 용량' : info.method === NEED ? '투약 방법' : null;
  };
  const dayDoses = childId ? dosesOn(childId, date) : [];
  const bySlot = SLOT_ORDER.map((slot) => {
    const all = dayDoses.filter((d) => d.slot === slot);
    const requested = all.filter((d) => !d.given && isRequested(d));
    const open = all.filter((d) => !d.given && !isRequested(d));
    return { slot, all, todo: open.filter((d) => !missingInfo(d)), missing: open.filter((d) => missingInfo(d)), given: all.filter((d) => d.given), requested };
  }).filter((g) => g.all.length);

  const picked = SLOT_ORDER.filter((s) => chosen[s]);
  const items = picked.flatMap((slot) =>
    (bySlot.find((g) => g.slot === slot)?.todo ?? [])
      .filter((d) => chosen[slot].includes(d.name))
      .map((d) => {
        const c = d.course;
        return {
          key: `${slot}|${c.visitId}|${d.name}`, slot, time: timeOf(slot), name: d.name, title: c.title,
          rx: { visitId: c.visitId, hospital: c.hospital, start: c.start, sourceType: c.sourceType },
          ...medInfo(d),
        };
      }),
  );
  const groups = groupItems(items);
  const asNeeded = [...new Set(courses.flatMap((c) => (details[String(c.visitId).replace(/^rx/, '')]?.medications ?? []).filter((m) => m.as_needed || isAsNeededUsage(m.usage)).map((m) => m.name)))];

  const problems = [
    !form.symptom.trim() && '현재 증상을 적어 주세요.',
    !items.length && '맡길 시간대와 약을 하나 이상 골라 주세요.',
    picked.some((s) => !chosen[s].length) && '약을 하나도 고르지 않은 시간대가 있어요. 약을 고르거나 시간대를 빼 주세요.',
    items.some((it) => !it.medicationId) && '약 정보를 아직 불러오는 중이에요. 잠시 뒤 다시 눌러 주세요.',
    items.length > 0 && !timesOk && '투약 요청 시각을 확인해 주세요.',
    !form.guardian.trim() && '보호자 이름을 적어 주세요.',
    !/^(010-?\d{4}-?\d{4}|\+8210\d{8})$/.test(form.phone.trim()) && '연락처를 010-1234-5678처럼 적어 주세요.',
    !form.sign && '서명해 주세요.',
    !finalOk && '마지막 확인에 체크해 주세요.',
  ].filter(Boolean);

  if (!child) return null;
  if (!courses.length) {
    // 새로고침 직후에는 처방 기록을 아직 받는 중이라 약이 없어 보여요. 받기 전에는 '불러오는 중'으로 보여요.
    const loading = !serverLoaded && !serverError;
    return (
      <RequestShell title="투약의뢰서" onTab={onTab} onBack={() => navigate(DAYCARE_PATH)}>
        {serverError && !serverLoaded ? (
          <MessageCard alert>
            처방 기록을 불러오지 못했어요.
            <Button variant="secondary" className="h-11" onClick={reloadServer}>다시 불러오기</Button>
          </MessageCard>
        ) : (
          <MessageCard>{loading ? '처방 기록을 불러오고 있어요.' : '어린이집에 맡길 약이 없어요. 정해진 때에 먹는 약을 모두 먹였거나 복용 기간이 끝났어요.'}</MessageCard>
        )}
      </RequestShell>
    );
  }

  const req = { childName: child.name, date, ...form, items, status: 'requested', result: null };
  const send = async () => {
    if (sendingRef.current) return;
    sendingRef.current = true;
    setSending(true); setSendError('');
    try {
      const created = await createMedicationRequest(childId, {
        request_date: date,
        daycare_name: form.daycare.trim() || null,
        class_name: form.klass.trim() || null,
        symptom: form.symptom.trim(),
        allergy: form.allergy.trim() || null,
        note: form.note.trim() || null,
        guardian_name: form.guardian.trim(),
        guardian_phone: form.phone.trim(),
        guardian_signature: form.sign,
        items: items.map((it) => ({ medication_id: it.medicationId, slot: it.slot, request_time: it.time })),
      });
      go('medication-request-sent', { created });
    } catch (e) {
      setSendError(e.message || '투약의뢰서를 보내지 못했어요.');
      sendingRef.current = false;
      setSending(false);
    }
  };

  if (mode === 'doc') {
    return (
      <RequestShell
        title="투약의뢰서 미리보기"
        sub={`${child.name}, ${shortDate(date)}`}
        onTab={onTab}
        onBack={() => setMode('edit')}
        showTabs={false}
        actions={{ mobile: (
          <div className="flex gap-2 lg:w-full lg:justify-end">
            <Button variant="secondary" onClick={() => setMode('edit')} className="flex-1 whitespace-nowrap !px-3 lg:flex-none lg:!px-5"><ChevronLeft size={18} aria-hidden />고치기</Button>
            <Button onClick={send} disabled={sending} className="flex-[2] whitespace-nowrap !px-3 lg:min-w-[240px] lg:flex-none"><Send size={17} className="mr-1.5" aria-hidden />{sending ? '보내는 중…' : '어린이집에 보내기'}</Button>
          </div>
        ) }}
      >
        <p className={`${CARD} flex items-start gap-2.5 text-15`}>
          <Info size={20} className="mt-0.5 shrink-0 text-brand" aria-hidden />보내기 전에 내용을 확인해 주세요. 출력용은 종이로 낼 때, 온라인 공유용은 선생님이 휴대폰으로 볼 때 쓰는 모양이에요.
        </p>
        {sendError && <ErrorBox boxRef={sendErrorRef} title="보내지 못했어요" messages={[sendError]} />}
        <DocTabs req={req} />
      </RequestShell>
    );
  }

  return (
    <RequestShell
      title="투약의뢰서 만들기"
      sub="복약 일정의 약만 넣고, 모르는 칸은 비워 둬요."
      onTab={onTab}
      onBack={() => navigate(DAYCARE_PATH)}
      showTabs={false}
      actions={{ mobile: <Button onClick={() => (problems.length ? setTried((n) => n + 1) : setMode('doc'))} className="lg:min-w-[220px]"><FileText size={18} className="mr-1.5" aria-hidden />문서 미리보기</Button> }}
    >
      <div className={CARD}>
        <Section step="1" title="아이와 어린이집">
          <div className="grid min-w-0 grid-cols-2 gap-x-3 gap-y-4 lg:grid-cols-3">
            <div className="col-span-2 min-w-0 lg:col-span-1"><Field label="아이 이름" required><input className={`${inputCls} !bg-sunk text-muted`} value={child.name} readOnly aria-readonly /></Field></div>
            <Field label="어린이집명"><input className={inputCls} value={form.daycare} onChange={set('daycare')} maxLength={100} placeholder="예: 햇살어린이집" /></Field>
            <Field label="반 이름"><input className={inputCls} value={form.klass} onChange={set('klass')} maxLength={50} placeholder="예: 새싹반" /></Field>
          </div>
          <Field label="현재 증상" required hint="병명이 아니라 지금 보이는 증상을 적어 주세요. 앱이 병명을 짐작해 넣지 않아요.">
            <textarea className={`${inputCls} h-24 py-3`} value={form.symptom} onChange={set('symptom')} maxLength={500} placeholder="예: 콧물과 기침이 있어요. 열은 없어요." />
          </Field>
        </Section>

        <Section step="2" title="날짜, 시간대, 약">
          <Field label="투약 날짜" required hint={`복용 기간 안에서 하루를 골라요 (${shortDate(today)} ~ ${shortDate(lastDay)})`}>
            <input type="date" className={inputCls} value={date} min={today} max={lastDay} onChange={(e) => { if (!e.target.value) return; dateTouched.current = true; setDate(e.target.value); }} />
          </Field>
          {/* fieldset은 기본 최소 폭이 내용 폭이라 모바일에서 넘쳐요 → min-w-0 */}
          <fieldset className="flex min-w-0 flex-col">
            <legend className="mb-1 text-14 font-semibold">어린이집에서 먹일 시간대 <span className="text-danger">*</span> <span className="font-normal text-muted">(여러 개 고를 수 있어요)</span></legend>
            {!bySlot.length && <p className="mt-1 rounded-xl bg-paper px-4 py-3 text-14 text-muted">이 날은 정해진 때에 먹을 약이 없어요. 다른 날을 골라 주세요.</p>}
            {bySlot.map((g) => {
              const allGiven = !g.todo.length;
              const on = Boolean(chosen[g.slot]);
              const sel = chosen[g.slot] ?? [];
              return (
                <div key={g.slot} className="w-full min-w-0 border-b border-line">
                  <button
                    type="button"
                    aria-pressed={on}
                    disabled={allGiven}
                    onClick={() => toggleSlot(g)}
                    className={`flex min-h-14 w-full min-w-0 items-center gap-3 py-2.5 text-left ${allGiven ? 'cursor-not-allowed text-muted' : 'hover:bg-paper/60'}`}
                  >
                    <span className={`flex size-6 shrink-0 items-center justify-center rounded-[6px] border ${on ? 'border-brand bg-brand text-on-brand' : allGiven ? 'border-line bg-sunk' : 'border-edge bg-surface'}`} aria-hidden>{on && <Check size={16} strokeWidth={3} />}</span>
                    <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                      <span className="text-15 font-semibold">{g.slot}</span>
                      <span className="text-13 text-muted">
                        {allGiven
                          ? g.missing.length ? `맡길 수 있는 약 없음, 용량이나 투약 방법 확인 필요 ${g.missing.length}개` : g.requested.length && !g.given.length ? '이미 보낸 투약의뢰서에 들어 있어요. 맡길 약 없음' : '이미 먹였다고 체크했어요. 맡길 약 없음'
                          : [`맡길 수 있는 약 ${g.todo.length}개`, g.given.length && `이미 먹인 ${g.given.length}개 제외`, g.requested.length && `이미 보낸 ${g.requested.length}개 제외`, g.missing.length && `확인 필요 ${g.missing.length}개 제외`].filter(Boolean).join(', ')}
                      </span>
                    </span>
                    {on && <span className="shrink-0 text-13 font-semibold text-brand">{sel.length}개 선택</span>}
                  </button>
                  {on && (
                    <ul className="flex flex-col gap-1 pb-3 pl-9" aria-label={`${g.slot}에 맡길 약`}>
                      {g.todo.map((d) => (
                        <li key={d.key}>
                          <label className="flex min-h-11 w-full min-w-0 items-start gap-2.5 py-1.5">
                            <input type="checkbox" className="mt-0.5 size-5 shrink-0 accent-brand" checked={sel.includes(d.name)} onChange={() => toggleMed(g.slot, d.name)} />
                            <span className="flex min-w-0 flex-1 flex-col">
                              <span className="break-all text-15 font-semibold">{d.name}</span>
                              <span className="text-13 text-muted">{[(medInfo(d).amount !== NEED ? medInfo(d).amount : d.dose) || '1회 용량 확인 필요', withCommas(d.course.title)].filter(Boolean).join(', ')}</span>
                            </span>
                          </label>
                        </li>
                      ))}
                      {g.missing.map((d) => (
                        <li key={d.key} className="flex min-w-0 items-start gap-2.5 py-1.5 text-13 text-warn">
                          <AlertTriangle size={16} className="mt-0.5 shrink-0" aria-hidden /><span className="min-w-0 break-all">{d.name}: {missingInfo(d)}이 처방에 없어 넣을 수 없어요. 처방 기록에서 확인해 주세요.</span>
                        </li>
                      ))}
                      {g.given.map((d) => (
                        <li key={d.key} className="flex min-w-0 items-start gap-2.5 py-1.5 text-13 text-muted">
                          <Check size={16} className="mt-0.5 shrink-0" aria-hidden /><span className="min-w-0 break-all">{d.name}: 이미 먹였어요(넣지 않음)</span>
                        </li>
                      ))}
                      {g.requested.map((d) => (
                        <li key={d.key} className="flex min-w-0 items-start gap-2.5 py-1.5 text-13 text-muted">
                          <Check size={16} className="mt-0.5 shrink-0" aria-hidden /><span className="min-w-0 break-all">{d.name}: 이미 보낸 투약의뢰서에 들어 있어요(넣지 않음)</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              );
            })}
          </fieldset>
          {picked.length > 0 && (
            <div className="flex min-w-0 flex-col gap-3">
              <p className="text-14 font-semibold">투약 요청 시각</p>
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                {picked.map((s) => (
                  <label key={s} className="flex min-w-0 flex-col gap-1 text-13 text-muted">{s}
                    <input type="time" className={inputCls} value={timeOf(s)} onChange={(e) => { setTimes((t) => ({ ...t, [s]: e.target.value })); setTimesOk(false); }} />
                  </label>
                ))}
              </div>
              <Check2 checked={timesOk} onChange={setTimesOk}>요청 시각을 확인했어요 (기본값은 복약 알림 시각이에요)</Check2>
            </div>
          )}
        </Section>

        <Section step="3" title="맡길 약 확인" aside={items.length > 0 && <span className="shrink-0 text-13 text-muted">{shortDate(date)}</span>}>
          {!items.length ? (
            <p className="text-15 text-muted">시간대와 약을 고르면 처방별로 정리돼요.</p>
          ) : (
            groups.map(({ rx, meds }) => (
              <div key={rx.visitId} className="flex min-w-0 flex-col gap-3">
                <p className={PILL}>{[withCommas(meds[0]?.title), rxLabel(rx)].filter(Boolean).join(', ')}</p>
                <ul className="flex flex-col gap-4">
                  {meds.map((m) => (
                    <li key={m.name} className="flex min-w-0 flex-col gap-1.5">
                      <span className="break-all text-15 font-semibold">{m.name}</span>
                      <dl className="grid grid-cols-2 gap-x-3 gap-y-2 text-14 lg:grid-cols-4">
                        {[['약 종류', m.kind], ['1회 용량', m.amount], ['횟수', `하루 ${m.slots.length}회 (${m.slots.map((s) => s.slot).join(', ')})`], ['투약 방법', m.method]].map(([k, v]) => (
                          <div key={k} className="min-w-0"><dt className="text-13 text-muted">{k}</dt><dd className={`break-words ${v === NEED ? 'font-semibold text-warn' : ''}`}>{v}</dd></div>
                        ))}
                      </dl>
                    </li>
                  ))}
                </ul>
              </div>
            ))
          )}
          {asNeeded.length > 0 && (
            <p className="flex items-start gap-2 text-14 text-muted">
              <Info size={17} className="mt-0.5 shrink-0" aria-hidden /><span className="min-w-0">필요할 때 쓰는 약({asNeeded.join(', ')})은 자동으로 넣지 않았어요. 맡기려면 아래 전달사항에 적어 주세요.</span>
            </p>
          )}
        </Section>

        <Section step="4" title="알레르기와 전달사항">
          <Field label="투약 관련 알레르기" hint="아이 정보의 알레르기를 미리 넣었어요. 고칠 수 있어요.">
            <input className={inputCls} value={form.allergy} onChange={set('allergy')} maxLength={200} placeholder="없으면 비워 두세요" />
          </Field>
          <Field label="추가 전달사항">
            <textarea className={`${inputCls} h-24 py-3`} value={form.note} onChange={set('note')} maxLength={1000} placeholder="예: 시럽은 잘 흔들어 먹여 주세요." />
          </Field>
        </Section>

        <Section step="5" title="보호자 확인">
          <div className="grid min-w-0 gap-x-3 gap-y-4 lg:grid-cols-2">
            <Field label="보호자 이름" required><input className={inputCls} value={form.guardian} onChange={set('guardian')} maxLength={50} placeholder="예: 김보호" /></Field>
            <Field label="연락처" required><input className={inputCls} inputMode="tel" value={form.phone} onChange={set('phone')} maxLength={20} placeholder="010-1234-5678" /></Field>
          </div>
          <Field as="div" label="서명" required><SignaturePad value={form.sign} onChange={set('sign')} label="보호자 서명" /></Field>
          <Check2 checked={finalOk} onChange={setFinalOk} className="rounded-xl bg-mark-soft px-4 py-3">
            위 내용대로 자녀의 투약을 어린이집에 의뢰하며, 투약으로 인한 책임은 의뢰자(보호자)에게 있음을 확인합니다.
          </Check2>
        </Section>
      </div>

      {tried > 0 && <ErrorBox boxRef={problemsRef} messages={problems} />}
    </RequestShell>
  );
}

/* ───────────────────────── 1-2) 보호자: 보낸 뒤 (공유 방법) ───────────────────────── */

export function MedicationRequestSentScreen({ go, onTab }) {
  const { state, pathname } = useLocation();
  const navigate = useNavigate();
  const created = state?.created ?? null;
  // 공유 토큰 원문은 이 화면의 메모리에만 둬요. 페이지 이동 기록(history.state)은 새로고침·브라우저 복원 때 디스크에 남을 수 있어서 바로 지워요.
  // 새로고침하면 링크를 다시 보여 줄 수 없고, 필요하면 새 링크를 만들어요(서버에는 해시만 있어요).
  const [shareToken] = useState(() => created?.share_token ?? null);
  useEffect(() => {
    if (state?.created?.share_token) navigate(pathname, { replace: true, state: { ...state, created: { ...state.created, share_token: null } } });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  if (!created) return <MedicationRequestResultScreen onTab={onTab} />;
  const req = fromServer(created);
  return (
    <RequestShell title="투약의뢰서를 보냈어요" sub={`${req.childName}, ${shortDate(req.date)}`} onTab={onTab} onBack={() => navigate(DAYCARE_PATH)}>
      <div className={CARD}>
        <Section className="!gap-2">
          <span className="mb-1 flex size-11 items-center justify-center rounded-pill bg-brand text-on-brand"><Check size={22} strokeWidth={3} aria-hidden /></span>
          <h2 className="text-20 font-bold text-brand [word-break:keep-all]">{req.daycare || '어린이집'}에 보낼 투약의뢰서를 만들었어요</h2>
          <p className="text-15">{shortDate(req.date)}, 약 {req.items.length}개. 선생님이 작성한 투약확인서는 기록의 어린이집 탭에서 볼 수 있어요.</p>
        </Section>
        <Section title="선생님께 전달하기">
          <ShareLink requestId={req.id} token={shareToken} expiresAt={created.share_expires_at} active={req.shareActive} />
        </Section>
        <Section>
          <div className="flex min-w-0 items-start gap-3">
            <Printer size={20} className="mt-0.5 shrink-0 text-brand" aria-hidden />
            <span className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="text-15 font-semibold">출력해서 약과 함께 보내기</span>
              <span className="text-13 text-muted">아래 '출력용(A4)'에서 PDF로 저장하거나 인쇄해요. 아래 칸은 선생님이 손으로 써요.</span>
            </span>
          </div>
        </Section>
      </div>
      <DocTabs req={req} />
      <Button variant="secondary" onClick={() => go('home')}>홈으로</Button>
    </RequestShell>
  );
}

/* ───────────────────────── 2) 교사: 투약확인서 작성 (공유 링크, 로그인 없음) ───────────────────────── */

export function MedicationRequestTeacherScreen() {
  // 링크의 '#' 뒤 토큰 — 서버로는 요청 본문으로만 보내요.
  const token = shareTokenOf(useLocation().hash);
  const [req, setReq] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [rows, setRows] = useState({});
  const [note, setNote] = useState('');
  const [teacher, setTeacher] = useState('');
  const [sign, setSign] = useState('');
  const [tried, setTried] = useState(0); // 빠진 칸이 있는 채로 누른 횟수 — 누를 때마다 안내가 다시 보이게 해요
  const [sending, setSending] = useState(false);
  const sendingRef = useRef(false); // 빠르게 두 번 눌러도 한 번만 보내요(상태는 다음 그리기에서야 바뀌어요)
  const [sendError, setSendError] = useState('');
  const problemsRef = useReveal(tried);
  const sendErrorRef = useReveal(sendError);
  const [view, setView] = useState('write'); // write | request

  // 공유 페이지는 검색에 나오지 않게 해요(링크가 어딘가에 올라가도 색인되지 않게).
  useEffect(() => {
    const meta = document.createElement('meta');
    meta.name = 'robots'; meta.content = 'noindex, nofollow';
    document.head.appendChild(meta);
    return () => meta.remove();
  }, []);

  const load = useCallback(async () => {
    // 같은 탭에서 다른 링크(#토큰)로 바뀌면 이전 의뢰서·입력값을 먼저 비워요.
    setReq(null); setLoadError(''); setRows({}); setNote(''); setTeacher(''); setSign(''); setTried(0); setSendError(''); setView('write'); setJustSent(false);
    if (!token) { setLoadError('링크를 찾을 수 없어요. 보호자에게 링크를 다시 받아 주세요.'); return; }
    try {
      const r = fromServer(await fetchSharedRequest(token));
      setReq(r);
      setRows(Object.fromEntries(r.items.map((it) => [it.key, { status: '', time: '', amount: '', reason: '' }])));
    } catch (e) {
      setLoadError(e.message);
    }
  }, [token]);
  useEffect(() => { load(); }, [load]);

  // 결과를 보내면 긴 입력 칸이 사라져요. 보냈다는 안내가 화면 밖에 남지 않게 맨 위로 올려요.
  const sentRef = useRef(null);
  const [justSent, setJustSent] = useState(false);
  useEffect(() => { if (justSent) sentRef.current?.scrollIntoView({ block: 'center' }); }, [justSent]);

  const shell = (children) => (
    <AppShell tab="home" onTab={() => {}} showTabs={false} showTopBar={false} width="reading" hero={<PageHero title="투약확인서 작성 (교사용)" />}>
      <Body className="!gap-4 !pt-0">{children}</Body>
    </AppShell>
  );
  if (loadError) return shell(<MessageCard alert>{loadError}</MessageCard>);
  if (!req) return shell(<MessageCard>투약의뢰서를 불러오고 있어요.</MessageCard>);

  const upd = (key, patch) => setRows((r) => ({ ...r, [key]: { ...r[key], ...patch } }));
  // 상태를 바꾸면 이전 상태에서 적은 용량·사유는 버린다. 완료만 처방 용량을 미리 채우고, 일부는 실제 양을 새로 적는다.
  // 시간은 완료↔일부 사이에서는 같은 투약이라 그대로 두고, 미투약으로 가면 지운다.
  const pick = (it, r, next) => {
    if (r.status === next) return;
    upd(it.key, {
      status: next,
      amount: next === 'given' && it.amount !== NEED ? it.amount : '',
      reason: '',
      time: next === 'not' ? '' : r.time,
    });
  };
  const problems = [
    ...req.items.flatMap((it) => {
      const r = rows[it.key] ?? {};
      if (!r.status) return [`${it.name}(${it.slot}) 결과를 골라 주세요.`];
      if (r.status !== 'not' && !r.time) return [`${it.name}(${it.slot}) 투약 시간을 적어 주세요.`];
      if (r.status !== 'not' && req.date === kstToday() && r.time > kstNowHHMM()) return [`${it.name}(${it.slot}) 투약 시간이 지금보다 늦어요. 실제로 먹인 시간을 적어 주세요.`];
      if (r.status !== 'not' && !r.amount.trim()) return [`${it.name}(${it.slot}) 투약 용량을 적어 주세요.`];
      if (r.status !== 'given' && !r.reason.trim()) return [`${it.name}(${it.slot}) ${r.status === 'not' ? '미투약' : '일부 투약'} 사유를 적어 주세요.`];
      return [];
    }),
    !teacher.trim() && '담당 교사 이름을 적어 주세요.',
    !sign && '서명해 주세요.',
  ].filter(Boolean);
  const done = req.status === 'done';
  // 투약일 전에는 의뢰서만 볼 수 있어요(한국 시간). 서버도 409로 막아요.
  const beforeDay = !done && kstToday() < req.date;
  const submit = async () => {
    if (problems.length) { setTried((n) => n + 1); return; }
    if (sendingRef.current) return;
    sendingRef.current = true;
    setSending(true); setSendError('');
    try {
      const saved = await submitSharedResult(token, {
        teacher_name: teacher.trim(),
        teacher_signature: sign,
        teacher_note: note.trim() || null,
        items: req.items.map((it) => {
          const r = rows[it.key];
          const given = r.status !== 'not';
          return { item_id: it.itemId, result: RESULT_VALUE[r.status], given_time: given ? r.time : null, given_amount: given ? r.amount.trim() : null, reason: r.status === 'given' ? null : r.reason.trim() || null };
        }),
      });
      setReq(fromServer(saved));
      setView('write'); // 보낸 뒤에는 '보낸 투약확인서' 탭이에요
      setJustSent(true);
    } catch (e) {
      setSendError(e.message);
      if (e.status === 409) load();
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  };
  const seg = (on, tone) => `inline-flex min-h-11 flex-1 items-center justify-center rounded-lg px-2 text-14 font-semibold ${on ? tone : 'text-muted hover:bg-paper'}`;

  const tabs = <Segments label="보기" value={view} onChange={setView} options={[['write', done ? '보낸 투약확인서' : '투약 결과 쓰기'], ['request', '보호자 의뢰서 보기']]} />;

  if (done) {
    return shell(
      <>
        <section ref={sentRef} role="status" className="flex flex-col gap-1 rounded-2xl border border-line bg-brand-soft p-5 shadow-lift lg:p-6">
          <h2 className="text-18 font-bold text-brand">투약확인서를 보호자에게 보냈어요</h2>
          <p className="text-14">보낸 내용은 아래에서 확인할 수 있어요. 고칠 일이 있으면 보호자에게 연락해 주세요.</p>
        </section>
        {tabs}
        {/* 두 탭이 같은 문서를 보여 주지 않게 나눠요. 의뢰서 탭에는 교사가 쓴 결과를 넣지 않아요. */}
        {view === 'request'
          ? <DocTabs key="request" req={{ ...req, result: null }} part="request" defaultTab="online" />
          : <DocTabs key="result" req={req} part="result" defaultTab="online" />}
      </>,
    );
  }
  if (beforeDay) {
    return shell(
      <>
        <p role="status" className="flex items-start gap-2.5 rounded-2xl border border-line bg-mark-soft p-5 text-15 text-mark-ink shadow-lift lg:p-6">
          <Clock size={20} className="mt-0.5 shrink-0" aria-hidden />투약일({fullDate(req.date)})부터 결과를 보낼 수 있어요. 지금은 의뢰서만 볼 수 있어요.
        </p>
        <DocTabs req={req} defaultTab="online" />
      </>,
    );
  }
  return shell(
    <>
      <div className={CARD}>
        <Section>
          <p className="flex items-start gap-2 rounded-xl bg-lav px-4 py-3 text-14 text-lav-ink">
            <Info size={18} className="mt-0.5 shrink-0" aria-hidden />보호자가 보낸 투약의뢰서예요. 약마다 실제로 먹인 결과를 적어 보내면 보호자가 앱에서 바로 확인해요.
          </p>
          {tabs}
        </Section>
        {view === 'write' && (
          <>
            <Section title={`${req.childName}, ${fullDate(req.date)}`} aside={<StatusBadge status={req.status} />} className="!gap-2">
              <p className="break-words text-14"><span className="text-muted">증상</span> {req.symptom}</p>
              <p className="break-words text-14"><span className="text-muted">알레르기</span> <span className={req.allergy ? 'font-semibold text-danger' : ''}>{req.allergy || '보호자가 적지 않음'}</span></p>
              {req.note && <p className="break-words text-14"><span className="text-muted">보호자 전달사항</span> {req.note}</p>}
            </Section>
            {req.items.map((it) => {
              const r = rows[it.key] ?? { status: '', time: '', amount: '', reason: '' };
              return (
                <Section key={it.key}>
                  <div className="flex min-w-0 flex-col gap-0.5">
                    <span className="text-13 font-semibold text-brand">{it.slot}, 요청 {it.time}</span>
                    <span className="break-all text-16 font-bold">{it.name}</span>
                    <span className="text-13 text-muted">{[it.kind, `1회 ${it.amount}`, it.method].join(', ')}</span>
                    <span className={`text-13 ${it.storage === NEED ? 'text-warn' : 'text-muted'}`}>보관: {it.storage}</span>
                  </div>
                  <div role="radiogroup" aria-label={`${it.name} ${it.slot} 투약 결과`} className="flex gap-1 rounded-xl bg-sunk p-1">
                    <button type="button" role="radio" aria-checked={r.status === 'given'} className={seg(r.status === 'given', 'bg-brand text-on-brand')} onClick={() => pick(it, r, 'given')}>투약 완료</button>
                    <button type="button" role="radio" aria-checked={r.status === 'partial'} className={seg(r.status === 'partial', 'bg-mark text-ink')} onClick={() => pick(it, r, 'partial')}>일부 투약</button>
                    <button type="button" role="radio" aria-checked={r.status === 'not'} className={seg(r.status === 'not', 'bg-danger text-white')} onClick={() => pick(it, r, 'not')}>미투약</button>
                  </div>
                  {r.status && r.status !== 'not' && (
                    <div className="grid min-w-0 grid-cols-2 gap-3">
                      <Field label="실제 투약 시간" required><input type="time" className={inputCls} value={r.time} max={req.date === kstToday() ? kstNowHHMM() : undefined} onChange={(e) => upd(it.key, { time: e.target.value })} /></Field>
                      <Field label="투약 용량" required><input className={inputCls} value={r.amount} maxLength={50} onChange={(e) => upd(it.key, { amount: e.target.value })} placeholder={r.status === 'partial' ? '예: 1mL, 절반쯤, 정확한 양 모름' : it.amount === NEED ? '예: 얇게 한 번' : it.amount} /></Field>
                    </div>
                  )}
                  {r.status && r.status !== 'given' && (
                    <Field label={r.status === 'not' ? '미투약 사유' : '일부만 먹인 사유'} required>
                      <input className={inputCls} value={r.reason} maxLength={300} onChange={(e) => upd(it.key, { reason: e.target.value })} placeholder={r.status === 'not' ? '예: 낮잠 중이라 깨우지 않았어요' : '예: 절반쯤 먹고 뱉었어요'} />
                    </Field>
                  )}
                </Section>
              );
            })}
            <Section title="특이사항과 담당 교사">
              <Field label="특이사항"><textarea className={`${inputCls} h-24 py-3`} value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} placeholder="예: 먹은 뒤 잘 놀았어요." /></Field>
              <Field label="담당 교사 이름" required><input className={inputCls} value={teacher} maxLength={50} onChange={(e) => setTeacher(e.target.value)} placeholder="예: 이선생" /></Field>
              <Field as="div" label="서명" required><SignaturePad value={sign} onChange={setSign} label="교사 서명" /></Field>
              {tried > 0 && <ErrorBox boxRef={problemsRef} messages={problems} />}
              {sendError && <ErrorBox boxRef={sendErrorRef} title="보내지 못했어요" messages={[sendError]} />}
              <Button onClick={submit} disabled={sending}><Send size={17} className="mr-1.5" aria-hidden />{sending ? '보내는 중…' : '보호자에게 결과 보내기'}</Button>
            </Section>
          </>
        )}
      </div>
      {view === 'request' && <DocTabs req={req} defaultTab="online" />}
    </>,
  );
}

/* ───────────────────────── 3) 보호자: 결과 보기 ───────────────────────── */

export function MedicationRequestResultScreen({ onTab }) {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const { state } = useLocation();
  const id = params.get('id');
  const list = state?.list ?? DAYCARE_PATH;
  return (
    <RequestShell title="투약 결과" onTab={onTab} onBack={() => navigate(list)}>
      {/* 지운 의뢰서 화면으로 뒤로 가기 하지 않게 주소를 바꿔 넣어요. */}
      <MedicationRequestResult key={id} id={id} onDeleted={() => navigate(list, { replace: true })} />
    </RequestShell>
  );
}

/** 의뢰서 상태를 색으로 구분해 맨 위에 보여 주는 카드 */
function StatusCard({ req, status, tone, children }) {
  return (
    <section className={`flex flex-col gap-2 rounded-2xl border border-line p-5 shadow-lift lg:p-6 ${tone}`}>
      <div className="flex items-center gap-2"><h2 className="min-w-0 flex-1 text-18 font-bold">{req.childName}, {shortDate(req.date)}</h2><StatusBadge status={status} /></div>
      {children}
    </section>
  );
}

/** 투약 결과 화면과 기록의 오른쪽 칸에서 같이 써요. 의뢰서마다 문서 탭과 공유 링크를 새로 열어요. */
export function MedicationRequestResult({ id, embedded = false, onShareChange, onDeleted }) {
  const [req, setReq] = useState(null);
  const [error, setError] = useState('');
  const shown = useRef(false);
  const [again, setAgain] = useState(0);
  const { ready, versionOf } = useRequestsSync();
  const latestVersionOf = useRef(versionOf);
  latestVersionOf.current = versionOf;
  const seenVersion = useRef(null); // 보이는 내용을 받기 시작한 때의 version
  useEffect(() => {
    let alive = true;
    let timer;
    if (!id) { setError('투약의뢰서를 찾을 수 없어요.'); return undefined; }
    if (!ready) return undefined;
    const versionAtStart = latestVersionOf.current; // 어느 아이의 의뢰서인지는 받아야 알아요.
    fetchMedicationRequest(id)
      .then((r) => {
        if (!alive) return;
        const next = fromServer(r);
        shown.current = true;
        seenVersion.current = versionAtStart(next.childId);
        setReq(next);
        setError('');
      })
      .catch((e) => {
        if (!alive) return;
        // 다시 받다가 실패하면 보던 내용을 그대로 두고 잠시 뒤 다시 받아요. 지워진 의뢰서(404)는 알려요.
        if (shown.current && e.status !== 404) timer = setTimeout(() => setAgain((n) => n + 1), RETRY_MS);
        else { setReq(null); setError(e.message); }
      });
    return () => { alive = false; clearTimeout(timer); };
  }, [id, ready, again]);
  // 화면을 열어 둔 동안 선생님이 결과를 보내면 version이 바뀌어 다시 받아요.
  const version = versionOf(req?.childId);
  useEffect(() => {
    if (!version || seenVersion.current === null || seenVersion.current === version) return;
    seenVersion.current = version;
    setAgain((n) => n + 1);
  }, [version, req]);
  const sum = resultSummary(req);
  const changeShare = (active) => {
    setReq((r) => ({ ...r, shareActive: active }));
    onShareChange?.(id, active);
  };
  return (
    <div className="flex min-w-0 flex-col gap-4">
      {error && <MessageCard alert>{error}</MessageCard>}
      {!error && !req && <MessageCard>불러오고 있어요.</MessageCard>}
      {req && (
        <>
          {sum ? (
            <>
              <StatusCard req={req} status={overallStatus(sum)} tone={sum.not || sum.partial ? 'bg-mark-soft' : 'bg-brand-soft'}>
                <p className="text-15">{resultSentence(sum)}</p>
                <div className="flex flex-wrap gap-1.5">
                  {['given', 'partial', 'not'].filter((s) => sum[s]).map((s) => <span key={s} className="inline-flex items-center gap-1"><StatusBadge status={s} /><span className="text-13 font-semibold">{sum[s]}</span></span>)}
                </div>
                <p className="text-13 text-muted">투약자 {req.result.teacher}{req.result.at ? `, ${dateTime(req.result.at)}` : ''}</p>
                <p className="text-13 text-muted">앱의 복약 체크는 자동으로 바뀌지 않아요. 먹인 약은 홈에서 직접 체크해 주세요.</p>
              </StatusCard>
              {/* 결과를 받은 뒤에도 링크 기간 동안은 링크로 의뢰서를 볼 수 있어요. 잘못 보냈으면 여기서 멈춰요. */}
              {req.shareActive && !isPast(req.shareExpiresAt) && <ConfirmedShareCard requestId={req.id} expiresAt={req.shareExpiresAt} onStopped={() => onShareChange?.(id, false)} />}
            </>
          ) : req.status === 'expired' ? (
            <StatusCard req={req} status="expired" tone="bg-sunk">
              <p className="text-15">링크 사용 기간이 지나 선생님의 투약확인서를 받지 못했어요.</p>
              <p className="text-13 text-muted">약을 먹였는지는 이 기록만으로 알 수 없어요. 어린이집에 직접 확인해 주세요.</p>
            </StatusCard>
          ) : (
            <>
              <StatusCard req={req} status={overallStatus(null, req.shareExpiresAt, req.shareActive)} tone="bg-mark-soft">
                <p className="text-15">{req.shareActive ? '선생님이 아직 투약확인서를 쓰지 않았어요.' : '공유를 멈춰서 선생님이 지금 링크를 열 수 없어요.'}</p>
              </StatusCard>
              <div className={CARD}><Section title="선생님께 다시 보내기"><ShareLink requestId={req.id} expiresAt={req.shareExpiresAt} active={req.shareActive} onActiveChange={changeShare} /></Section></div>
            </>
          )}
          <DocTabs req={req} defaultTab="online" columns={embedded} />
          {!sum && <DeleteRequestButton req={req} onDeleted={() => onDeleted?.(id)} />}
        </>
      )}
    </div>
  );
}

/**
 * 의뢰서 하나의 전체 상태 — 전체 목록·상세가 모두 이걸로 보여요.
 * 결과(counts) 없이 링크 마감이 지나면 '링크 만료', 마감 전에 보호자가 공유를 멈췄으면 '공유 중단' — 둘 다 미투약으로 세지 않아요.
 * 결과가 있으면 모두 먹임 → 투약 완료, 하나도 못 먹임 → 미투약, 그 밖(일부 투약이 있거나 섞임) → 일부 투약.
 */
export function overallStatus(counts, expiresAt, shareActive = true) {
  if (!counts) return isPast(expiresAt) ? 'expired' : shareActive === false ? 'stopped' : 'requested';
  const not = counts.not ?? counts.not_given ?? 0;
  if (!not && !counts.partial) return 'given';
  if (!counts.given && !counts.partial) return 'not';
  return 'partial';
}

/** 목록 한 줄 (기록 > 어린이집 탭) */
function RequestRow({ r, selected, onSelect }) {
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  const res = r.results;
  const status = overallStatus(res, r.share_expires_at, r.share_active);
  const text = res
    ? status === 'given'
      ? '모두 투약했어요'
      : [res.given && `투약 ${res.given}`, res.partial && `일부 ${res.partial}`, res.not_given && `미투약 ${res.not_given}`].filter(Boolean).join(', ')
    : status === 'expired' ? '결과를 받지 못했어요. 링크 사용 기간이 지났어요'
      : status === 'stopped' ? '공유를 멈췄어요. 새 링크를 만들면 다시 보낼 수 있어요'
        : `${r.daycare_name || '어린이집'} 확인을 기다리는 중`;
  return (
    <li>
      <button
        type="button"
        onClick={() => onSelect ? onSelect(r.request_id) : navigate(`/medication-request/result?id=${r.request_id}`, { state: { list: pathname + search } })}
        aria-current={selected || undefined}
        className={`flex w-full min-w-0 items-center gap-3 px-4 py-3.5 text-left lg:focus-visible:-outline-offset-4 ${selected ? 'bg-quiet' : 'hover:bg-paper/60'}`}
      >
        <span className={`flex size-9 shrink-0 items-center justify-center rounded-lg ${res ? 'bg-brand-soft text-brand' : 'bg-mark text-ink'}`} aria-hidden>
          {res ? <Check size={18} strokeWidth={2.5} /> : <Clock size={18} />}
        </span>
        <span className="flex min-w-0 flex-1 flex-col">
          {/* 데스크톱 왼쪽 칸은 1024px에서 좁아서, 자르지 않고 줄을 바꿔요. */}
          <span className="truncate text-15 font-semibold lg:whitespace-normal lg:[word-break:keep-all]">{shortDate(r.request_date)}, {r.slots.join(', ')}, 약 {r.item_count}개</span>
          <span className="truncate text-13 text-muted lg:whitespace-normal lg:[word-break:keep-all]">{text}</span>
        </span>
        {/* 결과를 받은 뒤 공유를 멈춰도 투약 결과는 함께 보여요. */}
        {onSelect && res && r.share_active === false && !isPast(r.share_expires_at) ? (
          <span className="flex shrink-0 flex-col items-end gap-1">
            <StatusBadge status={status} />
            <StatusBadge status="stopped" />
          </span>
        ) : <StatusBadge status={status} />}
      </button>
    </li>
  );
}

const RETRY_MS = 5_000; // 바뀐 의뢰서를 받지 못했을 때 다시 받기까지

const VERSION_WAIT_MS = 2_000; // 버전을 받지 못해도 의뢰서를 보여 주기까지 기다리는 시간

/**
 * versionOf(아이): 그 아이의 투약의뢰서가 바뀌면 달라지는 값. 5초마다 확인해요(records.jsx).
 * ready: 의뢰서를 받기 시작해도 되는지. 버전을 먼저 알아야, 받는 사이에 온 결과를 놓치지 않고 같은 것을 두 번 받지도 않아요.
 */
function useRequestsSync() {
  const { syncVersionOf, syncVersionsKnown } = useRecords();
  const [waited, setWaited] = useState(false);
  useEffect(() => {
    if (syncVersionsKnown) return undefined;
    const timer = setTimeout(() => setWaited(true), VERSION_WAIT_MS);
    return () => clearTimeout(timer);
  }, [syncVersionsKnown]);
  return {
    ready: syncVersionsKnown || waited,
    versionOf: (childId) => (childId ? syncVersionOf(String(childId)).requests : ''),
  };
}

const LIST_BATCH = 50; // 서버가 한 번에 주는 가장 많은 개수

/**
 * 아이의 투약의뢰서 목록. 서버가 전체 개수를 알려 주지 않아서, 끝까지 이어 받은 뒤 화면에서 쪽을 나눠요(먼저 받은 것부터 보여요).
 * 아이가 바뀌면 처음부터 다시 받아서, 다른 아이 목록이 잠깐이라도 보이지 않게 해요.
 */
export function useRequestList(childId) {
  const [state, setState] = useState({ items: [], status: 'loading', error: '' });
  const alive = useRef(0);
  const { ready, versionOf } = useRequestsSync();
  const version = versionOf(childId);
  const latestVersion = useRef(version);
  latestVersion.current = version;
  const seenVersion = useRef({ childId, version }); // 보이는 목록을 받기 시작한 때의 version
  const load = useCallback(async (from) => {
    const ticket = alive.current;
    setState((s) => ({ ...s, status: 'loading', error: '' }));
    try {
      for (let offset = from, more = true; more; offset += LIST_BATCH) {
        const list = await fetchMedicationRequests(childId, { offset, limit: LIST_BATCH });
        if (ticket !== alive.current) return;
        more = list.length === LIST_BATCH;
        const status = more ? 'loading' : 'ready';
        // 받는 사이에 새 의뢰서가 생기면 순서가 밀려 같은 것이 또 올 수 있어요.
        setState((s) => ({ items: [...s.items, ...list.filter((r) => !s.items.some((had) => had.request_id === r.request_id))], status, error: '' }));
      }
    } catch (e) {
      if (ticket === alive.current) setState((s) => ({ ...s, status: 'error', error: e.message || '투약의뢰서를 불러오지 못했어요.' }));
    }
  }, [childId]);
  useEffect(() => {
    alive.current += 1;
    setState({ items: [], status: 'loading', error: '' });
    if (childId && ready) {
      seenVersion.current = { childId, version: latestVersion.current };
      load(0);
    }
    return () => { alive.current += 1; };
  }, [childId, load, ready]);
  // 선생님이 결과를 보내거나 다른 기기에서 의뢰서가 바뀌면, 보던 목록을 둔 채 새로 받아 한 번에 바꿔요.
  const [again, setAgain] = useState(0);
  useEffect(() => {
    const before = seenVersion.current;
    if (!childId || !version || state.status === 'loading') return undefined;
    seenVersion.current = { childId, version };
    if (before.childId === childId && before.version === version) return undefined;
    const ticket = alive.current;
    let stopped = false;
    let timer;
    (async () => {
      try {
        const items = [];
        for (let more = true; more;) {
          const list = await fetchMedicationRequests(childId, { offset: items.length, limit: LIST_BATCH });
          if (stopped || ticket !== alive.current) return;
          items.push(...list);
          more = list.length === LIST_BATCH;
        }
        setState({ items: items.filter((r, i) => items.findIndex((x) => x.request_id === r.request_id) === i), status: 'ready', error: '' });
      } catch {
        // 보던 목록을 그대로 두고 잠시 뒤 다시 받아요.
        if (stopped) return;
        seenVersion.current = before;
        timer = setTimeout(() => setAgain((n) => n + 1), RETRY_MS);
      }
    })();
    return () => { stopped = true; clearTimeout(timer); };
  }, [childId, version, again, state.status]);
  // 링크를 바꿔도 받아 둔 목록은 그대로 두고, 해당 의뢰서의 상태만 바꿔요.
  const updateShare = (id, active) => {
    setState((s) => ({
      ...s,
      items: s.items.map((r) => r.request_id === id ? { ...r, share_active: active } : r),
    }));
  };
  const remove = (id) => setState((s) => ({ ...s, items: s.items.filter((r) => r.request_id !== id) }));
  return { ...state, updateShare, remove, retry: () => load(state.items.length) };
}

/** 결과를 받은 의뢰서의 공유 링크 — 새 링크는 만들 수 없고(서버도 409), 공유만 멈출 수 있어요. */
function ConfirmedShareCard({ requestId, expiresAt, onStopped }) {
  const [stopped, setStopped] = useState(false);
  const [notice, setNotice] = useState('');
  const until = dateTime(expiresAt);
  return (
    <div className={CARD}><Section title="선생님 링크">
      <p className="text-14 text-muted">{stopped ? '공유를 멈췄어요. 선생님께 보낸 링크는 더 이상 열리지 않아요. 받은 결과는 그대로예요.' : `보낸 링크로 ${until}까지 이 의뢰서를 볼 수 있어요. 잘못 보냈다면 공유를 멈춰 주세요.`}</p>
      {!stopped && <div className="flex"><StopShareButton requestId={requestId} onStopped={() => { setStopped(true); setNotice(''); onStopped(); }} onError={setNotice} /></div>}
      {notice && <p role="status" className="text-13 text-muted">{notice}</p>}
    </Section></div>
  );
}

/* ───────────────────────── 기록 > 어린이집 탭 ───────────────────────── */

/** 보낸 투약의뢰서 전체 — 투약일 최신순, 10개씩 쪽을 나눠요. 불러오는 중, 실패, 정말 없음을 나눠 보여요. */
export function MedicationRequestList({ list, selectedId, onSelect, page, onPage }) {
  const { items, status, error, retry } = list;
  const listTop = useRef(null);
  const shown = pageOf(items, page);
  if (status === 'loading' && !items.length) return <MessageCard>투약의뢰서를 불러오고 있어요.</MessageCard>;
  if (status === 'error' && !items.length) {
    return (
      <MessageCard alert>
        {error}
        <Button variant="secondary" className="h-11" onClick={retry}>다시 불러오기</Button>
      </MessageCard>
    );
  }
  if (!items.length) return <MessageCard>아직 보낸 투약의뢰서가 없어요. 맡길 약이 있으면 이 탭 위쪽의 ‘투약의뢰서 만들기’를 눌러 주세요.</MessageCard>;
  return (
    <section ref={listTop} aria-label="보낸 투약의뢰서" className="flex min-w-0 scroll-mt-16 flex-col gap-3 lg:gap-4">
      <ul className={`overflow-hidden rounded-2xl border border-line bg-surface shadow-lift ${insetDivider}`}>
        {shown.rows.map((r) => <RequestRow key={r.request_id} r={r} selected={r.request_id === selectedId} onSelect={onSelect} />)}
      </ul>
      <Pager {...shown} onPage={onPage} topRef={listTop} label="투약의뢰서" />
      {status === 'error' && (
        <>
          <p role="alert" className="text-center text-14 text-danger">나머지 투약의뢰서를 받지 못했어요.</p>
          <Button variant="secondary" onClick={retry}>다시 시도</Button>
        </>
      )}
    </section>
  );
}
