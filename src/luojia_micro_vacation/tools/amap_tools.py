import json
import logging
import math
import re
from typing import Any, Dict, List, Optional, Tuple

import requests

try:
    from langchain_core.tools import tool
except ImportError:  # pragma: no cover
    from langchain.tools import tool

from ..config import get_settings


AMAP_BASE_URL = "https://restapi.amap.com"
DEFAULT_TIMEOUT = 10
WHU_CENTER_LNG = 114.364514
WHU_CENTER_LAT = 30.536243
SERVICE_RADIUS_KM = 30.0
logger = logging.getLogger(__name__)
COORDINATE_PATTERN = re.compile(
    "^\\s*(-?\\d+(?:\\.\\d+)?)\\s*[,\\uFF0C]\\s*(-?\\d+(?:\\.\\d+)?)\\s*$"
)


def _get_amap_api_key() -> str:
    api_key = get_settings().amap_api_key
    if not api_key:
        raise ValueError(
            "\u672a\u8bfb\u53d6\u5230 AMAP_API_KEY\uff0c\u8bf7\u5148\u5728 .env "
            "\u6587\u4ef6\u4e2d\u914d\u7f6e\u3002"
        )
    return api_key


def _normalize_coordinate_pair(value: str) -> Optional[str]:
    match = COORDINATE_PATTERN.match(value)
    if not match:
        return None

    lng = float(match.group(1))
    lat = float(match.group(2))
    if not (-180 <= lng <= 180 and -90 <= lat <= 90):
        return None

    return f"{lng:.6f},{lat:.6f}"


def _split_coords(value: str) -> Tuple[float, float]:
    normalized = _normalize_coordinate_pair(value)
    if not normalized:
        raise ValueError("坐标格式无效，应为 'lng,lat'。")

    lng_text, lat_text = normalized.split(",", 1)
    return float(lng_text), float(lat_text)


def _haversine_km(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    earth_radius_km = 6371.0
    lng1_rad = math.radians(lng1)
    lat1_rad = math.radians(lat1)
    lng2_rad = math.radians(lng2)
    lat2_rad = math.radians(lat2)

    delta_lng = lng2_rad - lng1_rad
    delta_lat = lat2_rad - lat1_rad

    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(delta_lng / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return earth_radius_km * c


def _ensure_within_service_area(coords: str, label: str) -> None:
    lng, lat = _split_coords(coords)
    distance_km = _haversine_km(lng, lat, WHU_CENTER_LNG, WHU_CENTER_LAT)
    logger.info(
        "Geofence check label=%s coords=%s distance_km=%.2f",
        label,
        coords,
        distance_km,
    )
    if distance_km > SERVICE_RADIUS_KM:
        raise ValueError(
            "Error: 该地点严重偏离目标区域（跑到外地了），请重新从 search_poi 结果中挑选本地地点！"
        )


def _amap_get(path: str, params: Dict[str, Any]) -> Dict[str, Any]:
    response = requests.get(
        f"{AMAP_BASE_URL}{path}",
        params={**params, "key": _get_amap_api_key(), "output": "json"},
        timeout=DEFAULT_TIMEOUT,
    )
    response.raise_for_status()

    data = response.json()
    if data.get("status") != "1":
        info = data.get("info") or data.get("infocode") or "\u672a\u77e5\u9519\u8bef"
        raise ValueError(f"\u9ad8\u5fb7\u63a5\u53e3\u8c03\u7528\u5931\u8d25\uff1a{info}")

    return data


def _geocode_location(location: str) -> Tuple[str, str]:
    print(f"[amap_tools] geocode input location={location!r}", flush=True)
    logger.info("Amap geocode input location=%r", location)

    coordinate_pair = _normalize_coordinate_pair(location)
    if coordinate_pair:
        print(
            f"[amap_tools] geocode resolved directly location={location!r} -> {coordinate_pair}",
            flush=True,
        )
        logger.info(
            "Amap geocode resolved directly location=%r -> %s",
            location,
            coordinate_pair,
        )
        return coordinate_pair, location

    data = _amap_get("/v3/geocode/geo", {"address": location})
    geocodes = data.get("geocodes") or []
    if not geocodes:
        raise ValueError(
            f"\u672a\u627e\u5230\u5730\u70b9\u201c{location}\u201d\u5bf9\u5e94"
            "\u7684\u5750\u6807\uff0c\u8bf7\u5c1d\u8bd5\u63d0\u4f9b\u66f4\u5177"
            "\u4f53\u7684\u5730\u5740\u3002"
        )

    first_hit = geocodes[0]
    resolved_location = first_hit.get("location")
    if not resolved_location:
        raise ValueError(
            f"\u5730\u70b9\u201c{location}\u201d\u89e3\u6790\u6210\u529f\uff0c"
            "\u4f46\u7ed3\u679c\u4e2d\u7f3a\u5c11\u5750\u6807\u3002"
        )

    formatted_address = first_hit.get("formatted_address") or location
    print(
        "[amap_tools] geocode result "
        f"location={location!r} formatted_address={formatted_address!r} "
        f"coordinates={resolved_location}",
        flush=True,
    )
    logger.info(
        "Amap geocode result location=%r formatted_address=%r coordinates=%s",
        location,
        formatted_address,
        resolved_location,
    )
    return resolved_location, formatted_address


def _format_cost(poi: Dict[str, Any]) -> str:
    biz_ext = poi.get("biz_ext") or {}
    cost = biz_ext.get("cost") or biz_ext.get("avg_price")
    if cost in (None, "", []):
        return "\u672a\u77e5"
    return str(cost)


def _extract_poi_payload(poi: Dict[str, Any]) -> Dict[str, Any]:
    raw_location = poi.get("location") or ""
    longitude = None
    latitude = None
    if "," in raw_location:
        location_parts = raw_location.split(",", 1)
        longitude = location_parts[0].strip() or None
        latitude = location_parts[1].strip() or None

    raw_tags = poi.get("type") or ""
    tags = [tag.strip() for tag in raw_tags.split(";") if tag.strip()]

    return {
        "name": poi.get("name") or "\u672a\u77e5\u540d\u79f0",
        "address": poi.get("address") or poi.get("pname") or "\u5730\u5740\u7f3a\u5931",
        "location_coords": raw_location or None,
        "route_token": raw_location or None,
        "longitude": longitude,
        "latitude": latitude,
        "price": _format_cost(poi),
        "tags": tags,
    }


def _validate_route_endpoint(value: str, field_name: str) -> None:
    banned_tokens = ["|", "\uff5c", "\u5730\u5740\uff1a", "地址:", "\n", "\r"]
    if any(token in value for token in banned_tokens):
        raise ValueError(
            f"{field_name} \u5fc5\u987b\u662f\u7eaf\u51c0\u7684\u5730\u70b9\u540d"
            " \u6216 \u201clng,lat\u201d \u5750\u6807\uff0c\u7edd\u5bf9\u4e0d\u80fd"
            "\u4f20\u5165\u5e26\u201c\u5730\u5740\uff1a\u201d\u6216\u7ba1\u9053\u7b26"
            "\u53f7\u7684\u62fc\u63a5\u957f\u6587\u672c\u3002"
        )


@tool
def search_poi(location: str, keywords: str, radius: int = 3000) -> str:
    """Search nearby POIs and return a JSON string with clean POI fields, including route_token for later route planning."""
    safe_radius = max(1, min(int(radius), 50000))
    print(
        "[amap_tools] search_poi called "
        f"location={location!r} keywords={keywords!r} radius={radius} safe_radius={safe_radius}",
        flush=True,
    )
    logger.info(
        "search_poi called location=%r keywords=%r radius=%s safe_radius=%s",
        location,
        keywords,
        radius,
        safe_radius,
    )

    try:
        center, resolved_location = _geocode_location(location)
        print(
            f"[amap_tools] search_poi resolved center={center} resolved_location={resolved_location!r}",
            flush=True,
        )
        logger.info(
            "search_poi resolved center=%s resolved_location=%r",
            center,
            resolved_location,
        )
        data = _amap_get(
            "/v3/place/around",
            {
                "location": center,
                "keywords": keywords,
                "radius": safe_radius,
                "offset": 5,
                "page": 1,
                "extensions": "all",
                "sortrule": "distance",
            },
        )
        pois = data.get("pois") or []
        print(
            f"[amap_tools] search_poi result_count={len(pois)} for keywords={keywords!r}",
            flush=True,
        )
        logger.info(
            "search_poi result_count=%s for keywords=%r",
            len(pois),
            keywords,
        )

        structured_pois: List[Dict[str, Any]] = [
            _extract_poi_payload(poi) for poi in pois[:5]
        ]
        payload = {
            "query_location": location,
            "resolved_location": resolved_location,
            "center_coords": center,
            "keywords": keywords,
            "radius": safe_radius,
            "pois": structured_pois,
        }
        return json.dumps(payload, ensure_ascii=False)
    except requests.Timeout:
        return (
            "\u67e5\u8be2\u9ad8\u5fb7\u5468\u8fb9\u5546\u6237\u65f6\u8bf7\u6c42"
            "\u8d85\u65f6\uff0c\u8bf7\u7a0d\u540e\u518d\u8bd5\u3002"
        )
    except requests.RequestException as exc:
        return f"\u67e5\u8be2\u9ad8\u5fb7\u5468\u8fb9\u5546\u6237\u5931\u8d25\uff1a{exc}"
    except ValueError as exc:
        return str(exc)
    except Exception as exc:  # pragma: no cover
        return (
            f"\u67e5\u8be2\u9ad8\u5fb7\u5468\u8fb9\u5546\u6237\u65f6\u51fa\u73b0"
            f"\u5f02\u5e38\uff1a{exc}"
        )


@tool
def plan_walking_route(origin: str, destination: str) -> str:
    """Plan a walking route. origin and destination should use search_poi returned route_token first; they must be a clean place name or exact 'lng,lat' coordinates, never concatenated display text."""
    print(
        f"[amap_tools] plan_walking_route called origin={origin!r} destination={destination!r}",
        flush=True,
    )
    logger.info(
        "plan_walking_route called origin=%r destination=%r",
        origin,
        destination,
    )
    try:
        _validate_route_endpoint(origin, "origin")
        _validate_route_endpoint(destination, "destination")

        origin_coords, resolved_origin = _geocode_location(origin)
        destination_coords, resolved_destination = _geocode_location(destination)

        _ensure_within_service_area(origin_coords, "origin")
        _ensure_within_service_area(destination_coords, "destination")

        print(
            "[amap_tools] plan_walking_route resolved "
            f"origin={resolved_origin!r}({origin_coords}) "
            f"destination={resolved_destination!r}({destination_coords})",
            flush=True,
        )
        logger.info(
            "plan_walking_route resolved origin=%r(%s) destination=%r(%s)",
            resolved_origin,
            origin_coords,
            resolved_destination,
            destination_coords,
        )

        data = _amap_get(
            "/v3/direction/walking",
            {"origin": origin_coords, "destination": destination_coords},
        )
        paths = ((data.get("route") or {}).get("paths")) or []
        print(f"[amap_tools] plan_walking_route path_count={len(paths)}", flush=True)
        logger.info("plan_walking_route path_count=%s", len(paths))
        if not paths:
            return (
                f"\u672a\u80fd\u89c4\u5212\u4ece\u201c{resolved_origin}\u201d\u5230"
                f"\u201c{resolved_destination}\u201d\u7684\u6b65\u884c\u8def\u7ebf\u3002"
            )

        best_path = paths[0]
        distance_meters = int(float(best_path.get("distance", 0)))
        duration_seconds = int(float(best_path.get("duration", 0)))
        duration_minutes = max(1, math.ceil(duration_seconds / 60))
        print(
            "[amap_tools] plan_walking_route best_path "
            f"distance_meters={distance_meters} duration_minutes={duration_minutes}",
            flush=True,
        )
        logger.info(
            "plan_walking_route best_path distance_meters=%s duration_minutes=%s",
            distance_meters,
            duration_minutes,
        )

        return (
            f"\u4ece\u201c{resolved_origin}\u201d\u6b65\u884c\u5230"
            f"\u201c{resolved_destination}\u201d\u7ea6 {distance_meters} \u7c73\uff0c"
            f"\u9884\u8ba1\u8017\u65f6 {duration_minutes} \u5206\u949f\u3002"
        )
    except requests.Timeout:
        return (
            "\u67e5\u8be2\u9ad8\u5fb7\u6b65\u884c\u8def\u7ebf\u65f6\u8bf7\u6c42"
            "\u8d85\u65f6\uff0c\u8bf7\u7a0d\u540e\u518d\u8bd5\u3002"
        )
    except requests.RequestException as exc:
        return f"\u67e5\u8be2\u9ad8\u5fb7\u6b65\u884c\u8def\u7ebf\u5931\u8d25\uff1a{exc}"
    except ValueError as exc:
        return str(exc)
    except Exception as exc:  # pragma: no cover
        return (
            f"\u67e5\u8be2\u9ad8\u5fb7\u6b65\u884c\u8def\u7ebf\u65f6\u51fa\u73b0"
            f"\u5f02\u5e38\uff1a{exc}"
        )
