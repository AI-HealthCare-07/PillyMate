"""확정 화면과 같은 중복 기준의 경계값."""

import unittest
from datetime import date, timedelta

from app.services.prescription_duplicates import overlaps, same_med_name


class TestDuplicateCriteria(unittest.TestCase):
    def test_ocr_names(self):
        for a, b in [
            ("세파클러건조시럽(내복)/60mL/병", "세파클러 건조시럽"),
            ("오구멘틴듀오시럽228mg", "오구멘틴듀오시럽"),
            ("뮤코팩트시럽", "뮤코펙트시럽"),
            ("뮤코펙트시럽", "뮤코펙시럽"),
        ]:
            with self.subTest(a=a, b=b):
                self.assertTrue(same_med_name(a, b))

    def test_short_or_different_names(self):
        self.assertFalse(same_med_name("가나다", "가나다라"))
        self.assertFalse(same_med_name("세토펜현탁액", "뮤코펙트시럽"))
        self.assertFalse(same_med_name("", ""))

    def test_date_and_ratio_boundaries(self):
        today = date(2026, 12, 27)
        names = ["세토펜현탁액", "뮤코펙트시럽"]
        self.assertTrue(overlaps(today, "A", names, today - timedelta(days=3), "B", names))
        self.assertFalse(overlaps(today, "A", names, today - timedelta(days=4), "A", names))
        self.assertTrue(overlaps(today, "A", names, today, " A ", names[:1]))
        self.assertFalse(overlaps(today, "A", names, today, "B", names[:1]))
        self.assertFalse(overlaps(today, None, names, today, "병원 이름 없음", names[:1]))
        self.assertFalse(overlaps(today, "A", names + ["비오플산"], today, "A", names[:1]))

    def test_each_medication_pairs_once(self):
        today = date(2026, 12, 27)
        self.assertFalse(overlaps(today, "A", ["세토펜", "세토펜"], today, "B", ["세토펜"]))
        self.assertFalse(overlaps(today, "A", [""], today, "A", [""]))
