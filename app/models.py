# app/models.py
from typing import Literal, Optional, List
from pydantic import BaseModel

RideType = Literal["bike", "auto", "car"]
Platform = Literal["uber", "ola", "rapido"]


class RideOption(BaseModel):
    platform: Platform
    ride_type: RideType
    price: float          # INR
    eta_minutes: float    # pick-up ETA in minutes
    surge_mult: Optional[float] = None
    cancel_rate: Optional[float] = None  # 0..1


class CompareRidesRequest(BaseModel):
    source_lat: float
    source_lng: float
    dest_lat: float
    dest_lng: float
    time_slot: Literal["peak", "normal", "night"] = "normal"


class RideResult(BaseModel):
    platform: Platform
    ride_type: RideType
    price: float
    eta_minutes: float
    availability_percent: int
    value_score: float


class CompareRidesResponse(BaseModel):
    cheapest: RideResult
    best_value: RideResult
    most_comfortable: RideResult
    details: List[RideResult]

class RouteTextRequest(BaseModel):
    text: str


class ParsedRouteResponse(BaseModel):
    source_text: str
    destination_text: str
