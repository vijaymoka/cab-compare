# app/main.py

from typing import List

import httpx
import os
from fastapi import FastAPI, Request, Query
from fastapi.responses import PlainTextResponse

from .models import (
    CompareRidesRequest,
    CompareRidesResponse,
    RideResult,
    RideOption,
    RouteTextRequest,
    ParsedRouteResponse,
)
from .scoring import rank_options
from .geo import geocode_place

# ----- Config / environment -----

WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "YOUR_WA_TOKEN_HERE")
WHATSAPP_PHONE_ID = os.getenv("WHATSAPP_PHONE_ID", "YOUR_PHONE_ID_HERE")
WHATSAPP_API_URL = f"https://graph.facebook.com/v21.0/{WHATSAPP_PHONE_ID}/messages"

# This must match the "Verify token" you entered in Meta
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "vijay_moka_yashwitha")

app = FastAPI(title="Cab Compare MVP")


# ----- Helpers -----

def parse_route_text(raw: str) -> tuple[str, str]:
    """
    Very simple parser for things like:
    - 'from gachibowli to hitec city'
    - 'gachibowli to hitec city'
    - 'kukatpally - hitec city'
    """
    text = raw.strip().lower()

    # remove leading 'from '
    if text.startswith("from "):
        text = text[5:].strip()

    # try ' to ' separator
    if " to " in text:
        src, dst = text.split(" to ", 1)
    elif "-" in text:
        src, dst = text.split("-", 1)
    else:
        # fallback: treat first word as source, rest as dest
        parts = text.split()
        if len(parts) >= 2:
            src = parts[0]
            dst = " ".join(parts[1:])
        else:
            src = text
            dst = text

    return src.strip(), dst.strip()


def get_mock_options(req: CompareRidesRequest) -> List[RideOption]:
    """
    TEMP MOCK DATA:
    Later we'll replace this with real Uber/Ola/Rapido fetchers.
    """
    return [
        RideOption(platform="rapido", ride_type="bike", price=55, eta_minutes=4),
        RideOption(platform="ola", ride_type="auto", price=78, eta_minutes=5),
        RideOption(platform="uber", ride_type="car", price=130, eta_minutes=6),
    ]


# ----- Basic health check -----

@app.get("/")
def root():
    return {"message": "Cab Compare API is running"}


# ----- WhatsApp webhook verification (GET) -----

@app.get("/webhook/whatsapp", response_class=PlainTextResponse)
async def verify_webhook(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
):
    """
    This is called by Meta once when you click "Verify and save".
    If the token matches, we must echo back the hub.challenge string.
    """
    if hub_mode == "subscribe" and hub_verify_token == VERIFY_TOKEN:
        return hub_challenge or ""
    return "Invalid verification token"


# ----- WhatsApp webhook receiver (POST) -----

@app.post("/webhook/whatsapp")
async def whatsapp_webhook(request: Request):
    body = await request.json()

    # Basic extraction of the incoming message text:
    try:
        entry = body["entry"][0]
        changes = entry["changes"][0]
        value = changes["value"]
        messages = value.get("messages", [])
        if not messages:
            return {"status": "no messages"}

        msg = messages[0]
        from_number = msg["from"]
        msg_type = msg["type"]

        if msg_type == "text":
            user_text = msg["text"]["body"]
        else:
            # For now, ignore non-text messages
            user_text = ""
    except Exception as e:
        # In a real app, log this error somewhere
        return {"status": "error", "detail": str(e)}

    if not user_text:
        return {"status": "ignored"}

    # Call your compare-from-text logic
    route_req = RouteTextRequest(text=user_text)
    compare_resp: CompareRidesResponse = await compare_from_text(route_req)

    # Build a simple reply text
    cheapest = compare_resp.cheapest
    best = compare_resp.best_value
    comfy = compare_resp.most_comfortable

    reply_text = (
        "🚕 Best cabs for your route\n\n"
        f"Cheapest: {cheapest.platform} {cheapest.ride_type} – ₹{cheapest.price}, "
        f"ETA {cheapest.eta_minutes} min\n"
        f"Best Value: {best.platform} {best.ride_type} – ₹{best.price}, "
        f"ETA {best.eta_minutes} min\n"
        f"Most Comfortable: {comfy.platform} {comfy.ride_type} – ₹{comfy.price}, "
        f"ETA {comfy.eta_minutes} min\n"
    )

    # Send reply back to WhatsApp user (when you have real token + phone_id)
    async with httpx.AsyncClient(timeout=5.0) as client:
        await client.post(
            WHATSAPP_API_URL,
            headers={
                "Authorization": f"Bearer {WHATSAPP_TOKEN}",
                "Content-Type": "application/json",
            },
            json={
                "messaging_product": "whatsapp",
                "to": from_number,
                "type": "text",
                "text": {"body": reply_text},
            },
        )

    return {"status": "ok"}


# ----- Text parsing API -----

@app.post("/parse-route", response_model=ParsedRouteResponse)
def parse_route(req: RouteTextRequest):
    src, dst = parse_route_text(req.text)
    return ParsedRouteResponse(
        source_text=src,
        destination_text=dst,
    )


# ----- Compare-from-text with geocoding -----

@app.post("/compare-from-text", response_model=CompareRidesResponse)
async def compare_from_text(req: RouteTextRequest):
    """
    1) Parse free text like 'from gachibowli to hitec city'
    2) Geocode both ends to lat/lng
    3) Run the comparison engine (still using mocked ride options for now)
    """
    src_text, dst_text = parse_route_text(req.text)

    # Geocode both places
    src_lat, src_lng = await geocode_place(src_text)
    dst_lat, dst_lng = await geocode_place(dst_text)

    # Build a real CompareRidesRequest
    real_req = CompareRidesRequest(
        source_lat=src_lat,
        source_lng=src_lng,
        dest_lat=dst_lat,
        dest_lng=dst_lng,
        time_slot="normal",
    )

    # Get ride options (still mocked)
    options = get_mock_options(real_req)
    ranked = rank_options(options)

    def to_result(o: RideOption, avail: int, vscore: float) -> RideResult:
        return RideResult(
            platform=o.platform,
            ride_type=o.ride_type,
            price=o.price,
            eta_minutes=o.eta_minutes,
            availability_percent=avail,
            value_score=vscore,
        )

    cheapest_o, cheapest_avail, cheapest_vs = ranked["cheapest"]
    best_o, best_avail, best_vs = ranked["best_value"]
    comfy_o, comfy_avail, comfy_vs = ranked["most_comfortable"]

    details = [
        to_result(o, avail, vs) for (o, avail, vs) in ranked["all"]
    ]

    return CompareRidesResponse(
        cheapest=to_result(cheapest_o, cheapest_avail, cheapest_vs),
        best_value=to_result(best_o, best_avail, best_vs),
        most_comfortable=to_result(comfy_o, comfy_avail, comfy_vs),
        details=details,
    )
