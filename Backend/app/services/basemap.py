"""Fetch a 'before' baseline image from the Esri World Imagery basemap.

The Disaster module can auto-fetch a pre-event baseline for a coordinate straight
from the same Esri World Imagery service the Leaflet map renders. That imagery is a
few years old, so it serves as a natural 'before' scene for change-based confirmation
of a freshly-uploaded post-event image — the user only has to supply lat/lon.
"""
from __future__ import annotations

import math

import requests

# Same service the front-end Leaflet map uses (World_Imagery), via its export endpoint.
_EXPORT = ("https://services.arcgisonline.com/arcgis/rest/services/"
           "World_Imagery/MapServer/export")


def fetch_baseline(lat: float, lon: float, half_km: float = 1.5,
                   size: int = 768, timeout: float = 25.0) -> bytes | None:
    """Return JPEG bytes of the Esri basemap around (lat, lon), or None on failure.

    `half_km` is half the box side in kilometres (so the scene spans 2·half_km across);
    `size` is the output image edge in pixels.
    """
    try:
        lat_f, lon_f, half_f = float(lat), float(lon), float(half_km)
        if not (math.isfinite(lat_f) and math.isfinite(lon_f) and math.isfinite(half_f)):
            return None
        if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0):
            return None
        px_size = max(64, min(int(size), 2048))
        half_f = max(0.2, min(half_f, 25.0))
        d_lat = half_f / 111.0
        d_lon = half_f / (111.0 * max(0.2, math.cos(math.radians(lat_f))))
        bbox = f"{lon_f - d_lon},{lat_f - d_lat},{lon_f + d_lon},{lat_f + d_lat}"
        params = {
            "bbox": bbox, "bboxSR": "4326", "imageSR": "4326",
            "size": f"{px_size},{px_size}", "format": "jpg", "f": "image",
        }
        with requests.get(_EXPORT, params=params, timeout=timeout) as r:
            if r.status_code == 200 and r.headers.get("Content-Type", "").startswith("image") and r.content:
                return r.content
    except Exception:
        pass
    return None
