import { alarmSlots } from '../../state/records.jsx';

// MY 요약과 알림 목록 모두 시작 전 처방까지 포함해요.
export function alarmGroups(childList, { coursesOf, courseStatus }) {
  return childList
    .filter((child) => child.role === 'OWNER')
    .map((child) => ({
      child,
      courses: coursesOf(child.id).filter((course) =>
        !courseStatus(course.visitId, course.start).ended && alarmSlots(course.schedule).length > 0
      ),
    }))
    .filter(({ courses }) => courses.length > 0);
}
