import pytest
from fit_files import (
    LAP,
    LAP_LAYOUT,
    LAP_LENGTHS_LAYOUT,
    LENGTH,
    LENGTH_LAYOUT,
    definition,
    fit_file,
    lap_values,
    length_values,
    message,
    zipped,
)

from garmin_personal_mcp import laps, lengths


def pool_swim(laps_values, lengths_values):
    return zipped(
        "123_ACTIVITY.fit",
        fit_file(
            definition(0, LAP, LAP_LENGTHS_LAYOUT),
            definition(1, LENGTH, LENGTH_LAYOUT),
            *(message(1, LENGTH_LAYOUT, length) for length in lengths_values),
            *(message(0, LAP_LENGTHS_LAYOUT, lap) for lap in laps_values),
        ),
    )


def test_one_row_per_length_with_units_names_and_laps(client):
    client.downloads[123] = pool_swim(
        [{254: 0, 35: 0, 32: 2}, {254: 1, 35: 2, 32: 1}],
        [
            length_values(),
            length_values({254: 1, 2: 1100000023, 3: 25100, 4: 25100, 5: 18}),
            length_values(
                {254: 2, 3: 30000, 4: 30000, 5: 0, 6: 0, 7: 0xFF, 9: 0xFF, 12: 0}
            ),
        ],
    )

    rows = lengths.get_activity_lengths(client, 123)

    assert rows[0] == {
        "length": 1,
        "lap": 1,
        "start_time": "2024-11-08T11:33:20+00:00",
        "length_type": "active",
        "swim_stroke": "freestyle",
        "timer_time_s": 22.4,
        "elapsed_time_s": 22.4,
        "total_strokes": 15,
        "avg_swimming_cadence": 40,
        "avg_speed_mps": 1.116,
        "avg_pace_s_per_100m": 89.6,
        "swolf": 37,
        "calories": 7,
    }
    assert [row["length"] for row in rows] == [1, 2, 3]
    assert [row["lap"] for row in rows] == [1, 1, 2]
    assert rows[1]["start_time"] == "2024-11-08T11:33:43+00:00"
    assert rows[2]["length_type"] == "idle"
    assert "avg_pace_s_per_100m" not in rows[2]


def test_swim_strokes_are_named_from_the_full_fit_table(client):
    client.downloads[123] = pool_swim(
        [], [length_values({7: 1}), length_values({254: 1, 7: 7})]
    )
    rows = lengths.get_activity_lengths(client, 123)
    assert [row["swim_stroke"] for row in rows] == ["backstroke", "im_by_round"]


def test_swolf_is_whole_seconds_plus_strokes_on_active_lengths_only(client):
    client.downloads[123] = pool_swim(
        [],
        [
            length_values(),
            length_values({254: 1, 4: 22600}),
            length_values({254: 2, 12: 0}),
            length_values({254: 3, 5: 0xFFFF}),
        ],
    )
    active, rounded_up, idle, no_strokes = lengths.get_activity_lengths(client, 123)
    assert active["swolf"] == 22 + 15
    assert rounded_up["swolf"] == 23 + 15
    assert "swolf" not in idle
    assert "swolf" not in no_strokes


def test_fields_the_device_did_not_record_are_left_out(client):
    client.downloads[123] = pool_swim(
        [], [length_values({2: 0xFFFFFFFF, 7: 0xFF, 9: 0xFF, 11: 0xFFFF})]
    )
    (row,) = lengths.get_activity_lengths(client, 123)
    assert "start_time" not in row
    assert "swim_stroke" not in row
    assert "avg_swimming_cadence" not in row
    assert "calories" not in row


def test_a_length_no_lap_covers_has_no_lap_number(client):
    client.downloads[123] = pool_swim(
        [{254: 0, 35: 0, 32: 1}], [length_values(), length_values({254: 1})]
    )
    first, second = lengths.get_activity_lengths(client, 123)
    assert first["lap"] == 1
    assert "lap" not in second


def test_lap_numbers_count_every_lap_in_file_order(client):
    client.downloads[123] = pool_swim(
        [{254: 0, 35: 0xFFFF, 32: 0xFFFF}, {254: 1, 35: 0, 32: 1}],
        [length_values()],
    )
    (row,) = lengths.get_activity_lengths(client, 123)
    assert row["lap"] == 2


def test_lengths_without_a_message_index_match_laps_by_position(client):
    client.downloads[123] = pool_swim(
        [{254: 0, 35: 0, 32: 1}, {254: 1, 35: 1, 32: 1}],
        [length_values({254: 0xFFFF}), length_values({254: 0xFFFF})],
    )
    rows = lengths.get_activity_lengths(client, 123)
    assert [row["lap"] for row in rows] == [1, 2]


def test_an_activity_that_is_not_a_pool_swim_has_no_lengths(client):
    client.downloads[123] = zipped(
        "123_ACTIVITY.fit",
        fit_file(definition(0, LAP, LAP_LAYOUT), message(0, LAP_LAYOUT, lap_values())),
    )
    assert lengths.get_activity_lengths(client, 123) == []


def test_a_corrupt_fit_file_says_why(client):
    client.downloads[123] = zipped("123_ACTIVITY.fit", b"not a fit file at all")
    with pytest.raises(laps.LapsError, match="Couldn't read the FIT file"):
        lengths.get_activity_lengths(client, 123)
