import pytest

from core.entities import MAX_TAGS_PER_OPERATION, TAG_MAX_LENGTH, normalize_tag, normalize_tags
from core.schemas import TagFilter


def test_normalize_tags_lowercases_trims_and_deduplicates_preserving_order() -> None:
    assert normalize_tags(["  Поездка ", "такси", "ПОЕЗДКА", "Кафе"]) == ("поездка", "такси", "кафе")
    assert normalize_tags([]) == ()


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "#еда",
        "еда#1",
        "a,b",
        "две части",
        "таб\tтег",
        "перенос\nтег",
        "a" * (TAG_MAX_LENGTH + 1),
    ],
)
def test_normalize_tag_rejects_invalid_values(raw: str) -> None:
    with pytest.raises(ValueError):
        normalize_tag(raw)


def test_normalize_tag_allows_exact_max_length_and_unicode() -> None:
    max_tag = "я" * TAG_MAX_LENGTH
    assert normalize_tag(max_tag) == max_tag
    assert normalize_tag("  Еда-2026_v1  ") == "еда-2026_v1"


def test_normalize_tags_enforces_max_count_after_deduplication() -> None:
    twenty = [f"tag{i}" for i in range(MAX_TAGS_PER_OPERATION)]
    assert len(normalize_tags([*twenty, "TAG0", "tag1"])) == MAX_TAGS_PER_OPERATION

    twenty_one = [f"tag{i}" for i in range(MAX_TAGS_PER_OPERATION + 1)]
    with pytest.raises(ValueError):
        normalize_tags(twenty_one)

    assert len(normalize_tags(twenty_one, max_count=None)) == MAX_TAGS_PER_OPERATION + 1


def test_tag_filter_states_and_matching() -> None:
    # 1. Не задан
    inactive = TagFilter()
    assert not inactive.is_active
    assert not inactive.is_empty_match
    assert inactive.matches(())
    assert inactive.matches(("кафе",))

    # 2. Только теги (ИЛИ)
    by_tags = TagFilter(tags=("Кафе", "такси", "кафе"))
    assert by_tags.tags == ("кафе", "такси")
    assert by_tags.is_active
    assert not by_tags.is_empty_match
    assert by_tags.matches(("кафе",))
    assert by_tags.matches(("обед", "такси"))
    assert not by_tags.matches(("обед",))
    assert not by_tags.matches(())

    # 3. Только без тегов
    only_untagged = TagFilter(untagged=True)
    assert only_untagged.is_active
    assert not only_untagged.is_empty_match
    assert only_untagged.matches(())
    assert not only_untagged.matches(("кафе",))

    # 3b. Пустой список тегов + untagged=True
    empty_tags_untagged = TagFilter(tags=(), untagged=True)
    assert empty_tags_untagged.is_active
    assert not empty_tags_untagged.is_empty_match
    assert empty_tags_untagged.matches(())
    assert not empty_tags_untagged.matches(("кафе",))

    # 4. Теги ИЛИ без тегов
    combined = TagFilter(tags=("кафе",), untagged=True)
    assert combined.is_active
    assert not combined.is_empty_match
    assert combined.matches(())
    assert combined.matches(("кафе",))
    assert not combined.matches(("такси",))

    # 5. Пустой выбор (tags="" и untagged=False)
    empty_match = TagFilter(tags=(), untagged=False)
    assert empty_match.is_active
    assert empty_match.is_empty_match
    assert not empty_match.matches(())
    assert not empty_match.matches(("кафе",))


def test_tag_filter_rejects_invalid_tag() -> None:
    with pytest.raises(ValueError):
        TagFilter(tags=("#bad",))
