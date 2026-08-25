"""The colour-temperature curve over a day.

Used to draw the preview chart. This mirrors how KWin ramps between the day
and night temperatures across the transition windows knighttimed provides:

    night ─────╮                              ╭───────── night
                ╲                            ╱
                 ╲__ day ──────────────── __╱
              morning                  evening
          start    end              start    end

Interpolation is linear in Kelvin, which is what the shape of KWin's own ramp
looked like when sampled (see docs/FINDINGS.md). It is a preview, not a
simulation: KWin owns the real transition.

Times are treated as positions on a 24 h circle, so a ramp may cross midnight
and the evening may fall earlier in the day than the morning.
"""

from __future__ import annotations

from datetime import datetime, timedelta

SECONDS_PER_DAY = 24 * 60 * 60

from .bridge import Cycle


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * max(0.0, min(1.0, t))


def _into_day(when: datetime) -> float:
    """Seconds since midnight of `when`'s own day."""
    return when.hour * 3600 + when.minute * 60 + when.second + when.microsecond / 1e6


def temperature_at(when: datetime, cycle: Cycle, day_temp: int, night_temp: int) -> float:
    """Temperature at `when`, given one day's transition windows.

    Positions are compared modulo 24 h rather than by ordering the four
    boundaries. That keeps two cases correct that a start < end cascade gets
    wrong: a ramp that runs past midnight (warming at 23:00 for two hours),
    and a schedule whose evening precedes its morning (a night shift, or the
    two times simply entered the other way round).
    """
    now = _into_day(when)
    morning_start = _into_day(cycle.morning_start)
    morning_span = (cycle.morning_end - cycle.morning_start).total_seconds()
    evening_start = _into_day(cycle.evening_start)
    evening_span = (cycle.evening_end - cycle.evening_start).total_seconds()

    into_morning = (now - morning_start) % SECONDS_PER_DAY
    if 0 < morning_span and into_morning < morning_span:
        return _lerp(night_temp, day_temp, into_morning / morning_span)

    into_evening = (now - evening_start) % SECONDS_PER_DAY
    if 0 < evening_span and into_evening < evening_span:
        return _lerp(day_temp, night_temp, into_evening / evening_span)

    # On a plateau between the ramps: whichever one finished most recently
    # decides which level we are sitting at.
    since_morning = (now - morning_start - morning_span) % SECONDS_PER_DAY
    since_evening = (now - evening_start - evening_span) % SECONDS_PER_DAY
    return float(day_temp if since_morning < since_evening else night_temp)


def curve_points(cycle: Cycle, day_temp: int, night_temp: int,
                 samples: int = 288) -> list[dict[str, float]]:
    """Sample one midnight-to-midnight day.

    Returns {"x": hour 0.0..24.0, "y": kelvin} in the shape the chart binds to.
    """
    midnight = cycle.noon.replace(hour=0, minute=0, second=0, microsecond=0)
    step = timedelta(days=1) / samples
    return [
        {"x": i * 24.0 / samples,
         "y": temperature_at(midnight + step * i, cycle, day_temp, night_temp)}
        for i in range(samples + 1)
    ]
