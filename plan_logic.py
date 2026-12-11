"""Pure plan logic (no Tkinter, no database): parsing and totals.

Everything here works on plain dicts shaped like the exercises the UI keeps:
    {'amount': '4x', 'distance': '200m', 'description': '...', 'rest_time': '20s'}
so it can be tested without a display.
"""
from __future__ import annotations

from typing import Iterable, Optional

EXERCISE_FIELDS = ('amount', 'distance', 'description', 'rest_time')


def parse_distance(s: str) -> int:
    """'200m' -> 200. Raises ValueError for anything that is not a number of metres."""
    return int(s.replace('m', '').strip())


def parse_amount(s: str) -> int:
    """'4', '4x' or '4 x' -> 4. Raises ValueError if there is no leading number."""
    return int(s.split('x')[0].strip())


def exercise_total(exercise: dict) -> Optional[int]:
    """Metres for one exercise line (amount * distance), or None if it cannot be parsed."""
    try:
        return parse_amount(exercise['amount']) * parse_distance(exercise['distance'])
    except (ValueError, IndexError, KeyError, AttributeError):
        return None


def section_total(exercises: Iterable[dict]) -> int:
    """Sum of the valid exercise lines; unparseable lines count as 0."""
    return sum(t for t in (exercise_total(e) for e in exercises) if t is not None)


def plan_total(sections: Iterable[Iterable[dict]]) -> int:
    return sum(section_total(s) for s in sections)


def clean_exercise(exercise: dict) -> dict:
    """Only the persisted fields of an exercise (drops widgets and anything else)."""
    return {k: exercise[k] for k in EXERCISE_FIELDS}


def serialize_plan(sections: Iterable[Iterable[dict]]) -> tuple[list[dict], int]:
    """Build the saved representation of a plan.

    Returns (training_data, total_distance) where training_data is
    [{'exercises': [...], 'total': int}, ...]. Empty sections and exercise lines
    that cannot be parsed are left out, matching what the totals show.
    """
    data = []
    total = 0
    for exercises in sections:
        kept = [clean_exercise(e) for e in exercises if exercise_total(e) is not None]
        if not kept:
            continue
        sec_total = section_total(kept)
        data.append({'exercises': kept, 'total': sec_total})
        total += sec_total
    return data, total


def format_exercise(exercise: dict) -> str:
    return (f"{exercise['amount']} x {exercise['distance']} "
            f"{exercise['description']} (Rest: {exercise['rest_time']})")
