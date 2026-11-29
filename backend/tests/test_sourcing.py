from app.pipeline.sourcing import verify_sources
from app.schemas import (
    Assessment,
    Medicine,
    Objective,
    Plan,
    Segment,
    SoapNote,
    Subjective,
    Vital,
)


def segment(segment_id: int, text: str) -> Segment:
    return Segment(
        id=segment_id,
        consultation_id=1,
        seq=segment_id,
        speaker="doctor",
        raw_text=text,
        clean_text=text,
        language="en",
        confidence=0.95,
        start_ms=0,
        end_ms=1000,
        flagged=False,
        flag_reason=None,
        doctor_fixed=False,
        corrections=[],
    )


def note(medicines: list[Medicine], vitals: list[Vital]) -> SoapNote:
    return SoapNote(
        subjective=Subjective(),
        objective=Objective(vitals=vitals),
        assessment=Assessment(),
        plan=Plan(medicines=medicines),
    )


def medicine(brand: str, source_ids: list[int]) -> Medicine:
    return Medicine(id="med1", brand=brand, source_segment_ids=source_ids)


def test_medicine_without_source_is_flagged() -> None:
    flags = verify_sources(note([medicine("Dolo 650", [])], []), [])
    assert len(flags) == 1
    assert flags[0].type == "unsourced"
    assert flags[0].severity == "block"


def test_cited_segment_must_mention_the_drug() -> None:
    segments = [segment(1, "The patient is fine")]
    flags = verify_sources(note([medicine("Dolo 650", [1])], []), segments)
    assert len(flags) == 1
    assert flags[0].related_item_id == "med1"


def test_missing_cited_segment_is_flagged() -> None:
    flags = verify_sources(note([medicine("Dolo 650", [99])], []), [segment(1, "Dolo 650")])
    assert len(flags) == 1
    assert flags[0].type == "unsourced"


def test_supported_medicine_and_vital_are_clean() -> None:
    segments = [segment(1, "Dolo 650 after food"), segment(2, "Kal raat 101 tha")]
    result = verify_sources(
        note(
            [medicine("Dolo 650", [1])],
            [Vital(id="vit1", name="Temperature", value="101", source_segment_ids=[2])],
        ),
        segments,
    )
    assert result == []
