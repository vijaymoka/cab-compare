# app/geo.py
import httpx
from typing import Tuple

# TODO: replace this with your real token from Mapbox
MAPBOX_TOKEN = "pk.eyJ1Ijoia2gtdmlqYXkiLCJhIjoiY21pMHBpN2ZuMHFwbTJvc2NpdmtqNXdlNSJ9.m1LhOCnpsJE89a5E0HUSSQ"

GEOCODE_BASE_URL = "https://api.mapbox.com/geocoding/v5/mapbox.places/{query}.json"


async def geocode_place(place: str) -> Tuple[float, float]:
    """
    Returns (lat, lng) for a place name using Mapbox Geocoding API.
    Raises ValueError if nothing found.
    """
    query = place.strip()
    if not query:
        raise ValueError("Empty place name")

    url = GEOCODE_BASE_URL.format(query=query.replace(" ", "%20"))

    async with httpx.AsyncClient(timeout=5.0) as client:
        resp = await client.get(
            url,
            params={
                "access_token": MAPBOX_TOKEN,
                "limit": 1,
                # Optional: bias to India / Hyderabad
                # "country": "IN"
            },
        )
    resp.raise_for_status()
    data = resp.json()

    features = data.get("features", [])
    if not features:
        raise ValueError(f"No geocoding result for '{place}'")

    # Mapbox center = [lng, lat]
    center = features[0].get("center", [])
    if len(center) < 2:
        raise ValueError(f"Invalid geocoding data for '{place}'")

    lng, lat = center[0], center[1]
    return lat, lng
