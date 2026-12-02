import asyncio
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.services.chat.service import ChatService


def test_empty_previous_prescriptions():
    service = ChatService()
    service.repo.get_previous_prescriptions = AsyncMock(return_value=[])

    current = SimpleNamespace(id=10)

    result = asyncio.run(service.get_previous_prescription_context(current, 1))

    assert result == []


def test_previous_prescription_summary():
    service = ChatService()

    previous = SimpleNamespace(
        prescription_date=date(2026, 11, 20),
        diagnosis_user_input="감기",
        medications=[
            SimpleNamespace(
                name="세토펜",
                ingredient="아세트아미노펜",
                dose_per_time=5,
                daily_count=3,
                total_days=5,
            )
        ],
    )

    service.repo.get_previous_prescriptions = AsyncMock(return_value=[previous])

    current = SimpleNamespace(id=10)

    result = asyncio.run(service.get_previous_prescription_context(current, 1))

    assert result == [
        {
            "label": "지난 처방",
            "prescription_date": "2026-11-20",
            "diagnosis": "감기",
            "medications": [
                {
                    "name": "세토펜",
                    "ingredient": "아세트아미노펜",
                }
            ],
        }
    ]

    service.repo.get_previous_prescriptions.assert_awaited_once_with(current, 1, limit=3)
