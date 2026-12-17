import { medKey } from '../state/records.jsx';

/**
 * 복약 기록 묶음·중복 안내 도우미 — 홈 '오늘 먹을 약'과 기록 탭 복약 달력 팝오버가 함께 써요.
 * 서로 다른 처방의 약은 합치거나 숨기지 않고 처방별로 나눠 보여 줘요.
 */

/** 처방별로 묶어요. 순서는 일정에 나온 순서 그대로예요. */
export function byCourse(doses) {
  const groups = new Map();
  for (const d of doses) {
    if (!groups.has(d.course.id)) groups.set(d.course.id, { course: d.course, doses: [] });
    groups.get(d.course.id).doses.push(d);
  }
  return [...groups.values()].map((g) => {
    const given = g.doses.filter((d) => d.given).length;
    return { ...g, given, done: given === g.doses.length };
  });
}

/** 처방 전체 약 목록(이 때의 약만이 아니라) — 점심 약만 같은 다른 처방을 같은 처방으로 보지 않게 해요. */
const allMedKeys = (course) => [...new Set(course.schedule.flatMap((x) => x.items.map(([name]) => medKey(name))))].sort().join(',');
const courseSig = (course) => `${course.start}|${course.hospital}|${allMedKeys(course)}`;

/**
 * 하루 안내(시간대마다 반복하지 않고 하루에 한 번) — 두 가지를 따로 판단해요.
 * 1) 중복 등록 의심: 같은 날·같은 병원·처방 전체 약 목록이 같은 처방이 두 건 이상
 *    (확정 단계 비교 화면이 생기기 전에 등록된 기록일 수 있어요)
 * 2) 같은 약 동시 복용: 그날 복용 기간인 처방 두 건 이상에 같은 이름의 약이 있어요(중복 등록 쌍은 한 건으로 묶은 뒤 비교).
 *    이름만 비교해요 — 성분이 같은지, 같이 먹여도 되는지는 판단하지 않아요(약 정보 담당 협의).
 */
export function getDayDoseNotices(doses) {
  const courses = [...new Map(doses.map((d) => [d.course.id, d.course])).values()];
  if (courses.length < 2) return { duplicates: [], shared: [] };
  const bySig = new Map();
  for (const c of courses) {
    const sig = courseSig(c);
    if (!bySig.has(sig)) bySig.set(sig, []);
    bySig.get(sig).push(c);
  }
  const groups = [...bySig.values()];
  const duplicates = groups.filter((list) => list.length > 1);
  const unique = new Set(groups.map((list) => list[0].id));
  const where = new Map();
  for (const d of doses) {
    if (!unique.has(d.course.id)) continue;
    const k = medKey(d.name);
    if (!where.has(k)) where.set(k, { name: d.name, courses: new Set() });
    where.get(k).courses.add(d.course.id);
  }
  const shared = [...where.values()].filter((v) => v.courses.size > 1).map((v) => v.name);
  return { duplicates, shared };
}

export function DayDoseNotices({ doses, notices = getDayDoseNotices(doses), className = '' }) {
  const { shared } = notices;
  if (!shared.length) return null;
  return (
    <div className={`flex flex-col gap-1 break-words text-13 text-muted ${className}`} role="note">
      <p>처방 여러 건에 같은 약이 있어요: {shared.join(', ')}. 같은 약을 겹쳐 쓰지 않도록 처방을 확인해 주세요.</p>
    </div>
  );
}
