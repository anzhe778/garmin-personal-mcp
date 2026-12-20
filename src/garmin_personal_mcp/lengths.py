import datetime

from . import fit, laps
from .fit_names import SWIM_STROKES

LENGTH_MESSAGE = 101
MESSAGE_INDEX = 254
MESSAGE_INDEX_MASK = 0x0FFF
START_TIME = 2
SWIM_STROKE = 7
CALORIES = 11
LENGTH_TYPE = 12
LAP_NUM_LENGTHS = 32
LAP_FIRST_LENGTH_INDEX = 35

LENGTH_TYPES = {0: "idle", 1: "active"}
LENGTH_FIELDS = (
    (4, "timer_time_s", 1000),
    (3, "elapsed_time_s", 1000),
    (5, "total_strokes", 1),
    (9, "avg_swimming_cadence", 1),
    (6, "avg_speed_mps", 1000),
)


def get_activity_lengths(client, activity_id: int) -> list[dict]:
    data = laps.fit_file(client, activity_id)
    try:
        lap_numbers = lap_numbers_by_length(data)
        return [
            length_row(number, message, lap_numbers)
            for number, message in enumerate(
                fit.messages(data, LENGTH_MESSAGE), start=1
            )
        ]
    except fit.FitDecodeError as exc:
        raise laps.LapsError(
            f"Couldn't read the FIT file of activity {activity_id}: {exc}. "
            "garmin_download_activity saves the original file if you want to "
            "inspect it."
        ) from exc


def lap_numbers_by_length(data: bytes) -> dict[int, int]:
    numbers = {}
    for number, lap in enumerate(fit.messages(data, laps.LAP_MESSAGE), start=1):
        if LAP_FIRST_LENGTH_INDEX not in lap or LAP_NUM_LENGTHS not in lap:
            continue
        first = lap[LAP_FIRST_LENGTH_INDEX]
        for index in range(first, first + lap[LAP_NUM_LENGTHS]):
            numbers[index] = number
    return numbers


def length_row(
    number: int, message: fit.FieldValues, lap_numbers: dict[int, int]
) -> dict:
    row: dict = {"length": number}
    index = message.get(MESSAGE_INDEX, number - 1) & MESSAGE_INDEX_MASK
    if index in lap_numbers:
        row["lap"] = lap_numbers[index]
    if START_TIME in message:
        start = laps.FIT_EPOCH + datetime.timedelta(seconds=message[START_TIME])
        row["start_time"] = start.isoformat()
    if LENGTH_TYPE in message:
        row["length_type"] = laps.enum_name(
            "length_type", LENGTH_TYPES, message[LENGTH_TYPE]
        )
    if SWIM_STROKE in message:
        row["swim_stroke"] = laps.enum_name(
            "swim_stroke", SWIM_STROKES, message[SWIM_STROKE]
        )
    for field, name, scale in LENGTH_FIELDS:
        if field not in message:
            continue
        value = message[field]
        if scale != 1:
            value = round(value / scale, 3)
        row[name] = value
    if row.get("avg_speed_mps"):
        row["avg_pace_s_per_100m"] = round(100 / row["avg_speed_mps"], 1)
    swolf = swolf_of(row)
    if swolf is not None:
        row["swolf"] = swolf
    if CALORIES in message:
        row["calories"] = message[CALORIES]
    return row


def swolf_of(row: dict) -> int | None:
    if row.get("length_type") != "active":
        return None
    if not row.get("total_strokes") or not row.get("timer_time_s"):
        return None
    return round(row["timer_time_s"]) + row["total_strokes"]
