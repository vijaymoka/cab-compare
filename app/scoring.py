# app/scoring.py
from typing import List, Literal, Optional
from .models import RideOption, RideType, Platform


def comfort_score(ride_type: RideType) -> float:
    return {
        "bike": 0.4,
        "auto": 0.7,
        "car": 1.0,
    }[ride_type]


def base_reliability(platform: Platform) -> float:
    return {
        "uber":   0.8,
        "ola":    0.6,
        "rapido": 0.9,
    }[platform]


def availability_score(
    option: RideOption,
    eta2_minutes: Optional[float] = None,
    time_slot: Literal["peak", "normal", "night"] = "normal"
) -> int:
    max_eta = 15
    proximity = max(0.0, min(1.0, 1 - (option.eta_minutes / max_eta)))

    # ETA stability
    if eta2_minutes is None:
        stability = 0.7
    else:
        delta = abs(option.eta_minutes - eta2_minutes)
        if delta <= 1:
            stability = 1.0
        elif delta <= 3:
            stability = 0.7
        elif delta <= 5:
            stability = 0.4
        else:
            stability = 0.2

    # Reliability
    if option.cancel_rate is not None:
        reliability = max(0.0, min(1.0, 1 - option.cancel_rate))
    else:
        reliability = base_reliability(option.platform)

    # Load / surge
    surge = option.surge_mult or 1.0
    if surge <= 1.0:
        load = 1.0
    elif surge <= 1.3:
        load = 0.8
    elif surge <= 1.6:
        load = 0.6
    elif surge <= 2.0:
        load = 0.4
    else:
        load = 0.2

    w_prox, w_stab, w_rel, w_load = 0.35, 0.20, 0.30, 0.15

    score_0_1 = (
        w_prox * proximity +
        w_stab * stability +
        w_rel  * reliability +
        w_load * load
    )
    return int(round(score_0_1 * 100))


def best_value_score(
    option: RideOption,
    min_price: float,
    min_eta: float,
    availability_percent: int
) -> float:
    price_score = min_price / option.price if option.price > 0 else 0.0
    eta_score = min_eta / option.eta_minutes if option.eta_minutes > 0 else 0.0
    avail = availability_percent / 100.0
    comfort = comfort_score(option.ride_type)

    w_price, w_eta, w_avail, w_comfort = 0.45, 0.20, 0.20, 0.15

    return (
        w_price   * price_score +
        w_eta     * eta_score +
        w_avail   * avail +
        w_comfort * comfort
    )


def rank_options(options: List[RideOption]) -> dict:
    min_price = min(o.price for o in options)
    min_eta   = min(o.eta_minutes for o in options)

    enriched = []
    for o in options:
        avail = availability_score(o)
        vscore = best_value_score(o, min_price, min_eta, avail)
        enriched.append((o, avail, vscore))

    cheapest = min(enriched, key=lambda x: x[0].price)
    best_val = max(enriched, key=lambda x: x[2])
    most_comfy = max(enriched, key=lambda x: comfort_score(x[0].ride_type))

    return {
        "cheapest": cheapest,
        "best_value": best_val,
        "most_comfortable": most_comfy,
        "all": enriched,
    }
