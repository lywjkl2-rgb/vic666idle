"""G01 experimental arithmetic only. No game state or unobserved data."""
from decimal import Decimal as D, ROUND_CEILING, ROUND_HALF_UP


def evaluate(name, cost, speed, rate, base, multiplier="1", *, boost="0",
             progress=0, observations=(), turn=0, available=True):
    """observations: (entity, fact, last_seen, weight). One effect per fact."""
    if not available or rate is None or D(str(rate)) <= 0:
        return None
    latest = {}
    for entity, fact, seen, weight in observations:
        if not 0 <= seen <= turn:
            raise ValueError("observation outside history")
        key = entity, fact
        if key not in latest or seen > latest[key][0]:
            latest[key] = seen, weight
        elif seen == latest[key][0] and weight != latest[key][1]:
            raise ValueError("conflicting fact")
    reasons = {}
    for key, (seen, weight) in latest.items():
        reliability = max(D(".2"), 1 - D(".1") * (turn - seen))
        reasons[key] = D(str(weight)) * reliability
    remaining = D(cost) * D(speed) * (1 - D(boost)) - D(str(progress))
    turns = max(1, int((remaining / D(str(rate))).to_integral_value(rounding=ROUND_CEILING)))
    score = (D(base) + sum(reasons.values())) * D(multiplier) / turns
    return dict(name=name, turns=turns, reasons=reasons,
                score=score.quantize(D(".01"), rounding=ROUND_HALF_UP))
