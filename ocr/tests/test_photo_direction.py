"""돌아간 사진의 좌표 보정과 재인식. CLOVA는 가짜 응답만 쓴다."""

from copy import deepcopy
from io import BytesIO
from math import pi
from unittest.mock import Mock, call

import pytest
from PIL import Image

from ocr import ClovaCredentials, OcrParseError, OcrRecognitionError, OcrRequestError, ocr_pipeline, run_ocr
from ocr.photo_direction import is_mostly_unreadable, needs_quarter_turn, rotate_image, turn_fields_upright
from ocr.tests.fake_clova_fields import fake_field, fake_medicine_bag_fields, fake_prescription_fields, rotate_fields

CREDENTIALS = ClovaCredentials("https://example.test", "test")


def picture(orientation=None):
    """왼쪽 위만 흰 사진."""
    image = Image.new("RGB", (40, 24))
    image.paste("white", (0, 0, 12, 12))
    buffer = BytesIO()
    if orientation:
        exif = Image.Exif()
        exif[274] = orientation
        image.save(buffer, "JPEG", exif=exif)
    else:
        image.save(buffer, "PNG")
    return buffer.getvalue()


PNG = picture()


def request_mock(monkeypatch, *responses):
    request = Mock(side_effect=responses)
    monkeypatch.setattr(ocr_pipeline, "request_clova_ocr", request)
    return request


def read(image=PNG, source="PRESCRIPTION", timeout=15):
    return run_ocr(image, source, credentials=CREDENTIALS, timeout_seconds=timeout)


@pytest.mark.parametrize("angle", [pi / 2, -pi / 2, pi], ids=["D", "U", "L"])
@pytest.mark.parametrize(
    "source,make_fields", [("PILL_BAG", fake_medicine_bag_fields), ("PRESCRIPTION", fake_prescription_fields)]
)
def test_rotated_fields_match_upright(monkeypatch, source, make_fields, angle):
    fields = make_fields()
    assert turn_fields_upright(fields) is fields
    rotated = rotate_fields(fields, angle)
    original = deepcopy(rotated)
    request = request_mock(monkeypatch, fields, rotated)
    upright_result = read(source=source)
    assert read(source=source) == upright_result
    assert request.call_args_list == [call(PNG, "png", CREDENTIALS, 15)] * 2
    assert rotated == original


def test_missing_coordinates_and_short_boxes():
    field = fake_field("가나다", 0, 0)
    field["boundingPoly"]["vertices"] = [{}, {"y": 10}, {"x": -2, "y": 10}, {"x": -2}]
    fields = [field, fake_field("가", 0, 0), fake_field("나다", 0, 0)]
    turned = turn_fields_upright(fields)
    assert turned[0]["boundingPoly"]["vertices"][1]["x"] == 10
    assert all(min(point["x"], point["y"]) >= 0 for f in turned for point in f["boundingPoly"]["vertices"])
    tied = [field, fake_field("가나다", 0, 0)]
    assert turn_fields_upright(tied) is tied


@pytest.mark.parametrize("bullet", ["·", "•"])
def test_bullet_on_label(monkeypatch, bullet):
    fields = fake_medicine_bag_fields()
    label = next(f for f in fields if f["inferText"] == "병원정보")
    label["inferText"] = bullet + label["inferText"]
    request_mock(monkeypatch, fake_medicine_bag_fields(), fields)
    expected = read(source="PILL_BAG")["hospital_name"]
    assert expected and read(source="PILL_BAG")["hospital_name"] == expected


def vertical():
    return [fake_field("가나다", 30 * i, 0, width=12, height=50) for i in range(5)]


def unreadable(confidence=0.6):
    return [fake_field("가나다", 0, i * 30, confidence=confidence) for i in range(5)]


def test_direction_thresholds():
    assert not needs_quarter_turn(vertical()[:4])
    assert not needs_quarter_turn(vertical() + unreadable())
    assert not needs_quarter_turn(rotate_fields(unreadable(), pi / 2))
    assert not is_mostly_unreadable(unreadable(0.8))
    assert not is_mostly_unreadable([fake_field("가", 0, 0, confidence=0.1)])
    assert is_mostly_unreadable(unreadable() + unreadable(1)[:4])


def test_clockwise_quarter_turn_and_remaining_time(monkeypatch):
    request = request_mock(monkeypatch, vertical(), fake_prescription_fields())
    clock = Mock()
    clock.monotonic.side_effect = [100, 110, 110]
    monkeypatch.setattr(ocr_pipeline, "time", clock)
    assert read()["medications"]
    first, second = request.call_args_list
    assert first == call(PNG, "png", CREDENTIALS, 15)
    jpg, fmt, credentials, remaining = second.args
    assert (fmt, credentials, remaining) == ("jpg", CREDENTIALS, 5)
    with Image.open(BytesIO(jpg)) as image:
        assert image.format == "JPEG" and image.size == (24, 40)
        assert image.getpixel((18, 6))[0] > 240


def test_quarter_turn_never_falls_back(monkeypatch):
    request = request_mock(monkeypatch, vertical(), OcrRequestError())
    with pytest.raises(OcrRequestError):
        read()
    assert request.call_count == 2
    request = request_mock(monkeypatch, vertical())
    with pytest.raises(OcrRecognitionError):
        read(PNG[:12])
    assert request.call_count == 1
    request = request_mock(monkeypatch, vertical())
    with pytest.raises(OcrRequestError):
        read(timeout=4)
    assert request.call_count == 1


def test_half_turn_success(monkeypatch):
    request = request_mock(monkeypatch, unreadable(), fake_prescription_fields())
    assert read()["medications"]
    first, second = request.call_args_list
    assert 5 <= second.args[3] < first.args[3]
    with Image.open(BytesIO(second.args[0])) as image:
        assert image.size == (40, 24)
        assert image.getpixel((34, 18))[0] > 240


@pytest.mark.parametrize("second", [unreadable(), OcrRequestError(), []])
def test_half_turn_keeps_first_retake(monkeypatch, second):
    fields = fake_prescription_fields()
    for field in fields:
        field["inferConfidence"] = 0.4
    request = request_mock(monkeypatch, fields, second)
    assert read() == ocr_pipeline.build_result_from_fields(fields, "PRESCRIPTION")
    assert request.call_count == 2


@pytest.mark.parametrize("success", [True, False])
def test_half_turn_after_parse_error(monkeypatch, success):
    request = request_mock(monkeypatch, unreadable(), fake_prescription_fields() if success else OcrRequestError())
    parse = ocr_pipeline.prescription_parser.parse
    monkeypatch.setattr(
        ocr_pipeline.prescription_parser, "parse", Mock(side_effect=[ValueError(), parse(fake_prescription_fields())])
    )
    if success:
        assert read()["medications"]
    else:
        with pytest.raises(OcrParseError):
            read()
    assert request.call_count == 2


@pytest.mark.parametrize("confidence,timeout", [(0.6, 4), (0.91, 15)])
def test_no_retry_for_short_timeout_or_readable_retake(monkeypatch, confidence, timeout):
    request = request_mock(monkeypatch, unreadable(confidence))
    assert not read(timeout=timeout)["medications"]
    assert request.call_count == 1


def test_exif_before_rotation():
    with Image.open(BytesIO(rotate_image(picture(6), 180))) as image:
        assert image.size == (24, 40) and image.mode == "RGB"
        assert image.getpixel((6, 34))[0] > 240
        assert 274 not in image.getexif()


def test_oversized_photo(monkeypatch):
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)
    assert rotate_image(PNG, 90) is None


def test_quarter_turn_never_leads_to_a_third_request(monkeypatch):
    request = request_mock(monkeypatch, vertical(), unreadable())
    assert not read()["medications"]
    assert request.call_count == 2


def test_bad_polygon_still_gives_parse_error(monkeypatch):
    request_mock(monkeypatch, [{"inferText": "가나다", "boundingPoly": None}])
    with pytest.raises(OcrParseError):
        read()
