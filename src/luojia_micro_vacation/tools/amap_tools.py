from __future__ import annotations

import json
import logging
import math
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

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
    r"^\s*(-?\d+(?:\.\d+)?)\s*[,，]\s*(-?\d+(?:\.\d+)?)\s*$"
)


def _get_amap_api_key() -> str:
    api_key = get_settings().amap_api_key
    if not api_key:
        raise ValueError("未读取到 AMAP_API_KEY，请先在 .env 中配置。")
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


def _amap_get_v3(path: str, params: Dict[str, Any]) -> Dict[str, Any]:
    response = requests.get(
        f"{AMAP_BASE_URL}{path}",
        params={**params, "key": _get_amap_api_key(), "output": "json"},
        timeout=DEFAULT_TIMEOUT,
    )
    response.raise_for_status()

    data = response.json()
    if data.get("status") != "1":
        info = data.get("info") or data.get("infocode") or "未知错误"
        raise ValueError(f"高德接口调用失败：{info}")

    return data


def _amap_get_v4(path: str, params: Dict[str, Any]) -> Dict[str, Any]:
    response = requests.get(
        f"{AMAP_BASE_URL}{path}",
        params={**params, "key": _get_amap_api_key()},
        timeout=DEFAULT_TIMEOUT,
    )
    response.raise_for_status()

    data = response.json()
    errcode = data.get("errcode")
    if errcode not in (0, "0", None):
        info = data.get("errmsg") or data.get("errdetail") or "未知错误"
        raise ValueError(f"高德接口调用失败：{info}")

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

    data = _amap_get_v3("/v3/geocode/geo", {"address": location})
    geocodes = data.get("geocodes") or []
    if not geocodes:
        raise ValueError(f"未找到地点“{location}”对应的坐标，请尝试提供更具体的地址。")

    first_hit = geocodes[0]
    resolved_location = first_hit.get("location")
    if not resolved_location:
        raise ValueError(f"地点“{location}”解析成功，但结果中缺少坐标。")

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


def _validate_route_endpoint(value: str, field_name: str) -> None:
    banned_tokens = ["|", "｜", "地址：", "地址:", "\n", "\r"]
    if any(token in value for token in banned_tokens):
        raise ValueError(
            f"{field_name} 必须是纯净的地点名或 'lng,lat' 坐标，绝对不能传入带“地址：”或拼接说明的长文本。"
        )


def _resolve_route_endpoints(
    origin: str,
    destination: str,
    tool_name: str,
) -> Tuple[str, str, str, str]:
    _validate_route_endpoint(origin, "origin")
    _validate_route_endpoint(destination, "destination")

    origin_coords, resolved_origin = _geocode_location(origin)
    destination_coords, resolved_destination = _geocode_location(destination)

    _ensure_within_service_area(origin_coords, "origin")
    _ensure_within_service_area(destination_coords, "destination")

    print(
        f"[amap_tools] {tool_name} resolved "
        f"origin={resolved_origin!r}({origin_coords}) "
        f"destination={resolved_destination!r}({destination_coords})",
        flush=True,
    )
    logger.info(
        "%s resolved origin=%r(%s) destination=%r(%s)",
        tool_name,
        resolved_origin,
        origin_coords,
        resolved_destination,
        destination_coords,
    )
    return origin_coords, resolved_origin, destination_coords, resolved_destination


def _format_cost(poi: Dict[str, Any]) -> str:
    biz_ext = poi.get("biz_ext") or {}
    cost = biz_ext.get("cost") or biz_ext.get("avg_price")
    if cost in (None, "", []):
        return "未知"
    return str(cost)


def _extract_poi_payload(poi: Dict[str, Any]) -> Dict[str, Any]:
    raw_location = poi.get("location") or ""
    longitude = None
    latitude = None
    if "," in raw_location:
        longitude, latitude = [part.strip() or None for part in raw_location.split(",", 1)]

    raw_tags = poi.get("type") or ""
    tags = [tag.strip() for tag in raw_tags.split(";") if tag.strip()]

    return {
        "name": poi.get("name") or "未知名称",
        "address": poi.get("address") or poi.get("pname") or "地址缺失",
        "location_coords": raw_location or None,
        "route_token": raw_location or None,
        "longitude": longitude,
        "latitude": latitude,
        "price": _format_cost(poi),
        "tags": tags,
    }


def _build_route_payload(
    *,
    mode: str,
    origin_coords: str,
    resolved_origin: str,
    destination_coords: str,
    resolved_destination: str,
    distance_meters: int,
    duration_minutes: int,
    summary: str,
    extras: Optional[Dict[str, Any]] = None,
) -> str:
    payload: Dict[str, Any] = {
        "mode": mode,
        "origin": resolved_origin,
        "origin_coords": origin_coords,
        "destination": resolved_destination,
        "destination_coords": destination_coords,
        "distance_meters": distance_meters,
        "duration_minutes": duration_minutes,
        "summary": summary,
    }
    if extras:
        payload.update(extras)
    return json.dumps(payload, ensure_ascii=False)


def _ensure_iterable(value: Any) -> Iterable[Any]:
    if isinstance(value, list):
        return value
    if value in (None, "", {}):
        return []
    return [value]


def _extract_bicycling_path(v4_data: Dict[str, Any]) -> Dict[str, Any]:
    data_section = v4_data.get("data") or {}
    paths = data_section.get("paths") or []
    if isinstance(paths, dict):
        return paths
    if isinstance(paths, list) and paths:
        return paths[0]
    return {}


def _extract_first_transit(data: Dict[str, Any]) -> Dict[str, Any]:
    transits = ((data.get("route") or {}).get("transits")) or []
    if isinstance(transits, dict):
        return transits
    if isinstance(transits, list) and transits:
        return transits[0]
    return {}


def _extract_transit_line_summary(segments: Iterable[Any]) -> str:
    line_names: List[str] = []
    for segment in segments:
        bus_section = (segment or {}).get("bus") or {}
        for busline in _ensure_iterable(bus_section.get("buslines")):
            name = (busline or {}).get("name")
            if name:
                line_names.append(name)

        railway_section = (segment or {}).get("railway") or {}
        if isinstance(railway_section, dict):
            railway_name = railway_section.get("name")
            if railway_name:
                line_names.append(railway_name)

    unique_names: List[str] = []
    for name in line_names:
        if name not in unique_names:
            unique_names.append(name)

    return " -> ".join(unique_names[:4]) if unique_names else "公交换乘"


def _extract_transit_distance_meters(segments: Iterable[Any]) -> int:
    total_distance = 0
    for segment in segments:
        bus_section = (segment or {}).get("bus") or {}
        for busline in _ensure_iterable(bus_section.get("buslines")):
            try:
                total_distance += int(float((busline or {}).get("distance", 0)))
            except (TypeError, ValueError):
                continue

        railway_section = (segment or {}).get("railway") or {}
        if isinstance(railway_section, dict):
            try:
                total_distance += int(float(railway_section.get("distance", 0)))
            except (TypeError, ValueError):
                continue
    return total_distance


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
        data = _amap_get_v3(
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
        logger.info("search_poi result_count=%s for keywords=%r", len(pois), keywords)

        structured_pois = [_extract_poi_payload(poi) for poi in pois[:5]]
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
        return "查询高德周边商户时请求超时，请稍后再试。"
    except requests.RequestException as exc:
        return f"查询高德周边商户失败：{exc}"
    except ValueError as exc:
        return str(exc)
    except Exception as exc:  # pragma: no cover
        return f"查询高德周边商户时出现异常：{exc}"


@tool
def plan_walking_route(origin: str, destination: str) -> str:
    """Plan a walking route. origin and destination should use search_poi returned route_token first; they must be a clean place name or exact 'lng,lat' coordinates, never concatenated display text."""

    tool_name = "plan_walking_route"
    print(
        f"[amap_tools] {tool_name} called origin={origin!r} destination={destination!r}",
        flush=True,
    )
    logger.info("%s called origin=%r destination=%r", tool_name, origin, destination)

    try:
        (
            origin_coords,
            resolved_origin,
            destination_coords,
            resolved_destination,
        ) = _resolve_route_endpoints(origin, destination, tool_name)

        data = _amap_get_v3(
            "/v3/direction/walking",
            {"origin": origin_coords, "destination": destination_coords},
        )
        paths = ((data.get("route") or {}).get("paths")) or []
        print(f"[amap_tools] {tool_name} path_count={len(paths)}", flush=True)
        logger.info("%s path_count=%s", tool_name, len(paths))
        if not paths:
            return f"未能规划从“{resolved_origin}”到“{resolved_destination}”的步行路线。"

        best_path = paths[0]
        distance_meters = int(float(best_path.get("distance", 0)))
        duration_seconds = int(float(best_path.get("duration", 0)))
        duration_minutes = max(1, math.ceil(duration_seconds / 60))
        print(
            f"[amap_tools] {tool_name} best_path distance_meters={distance_meters} duration_minutes={duration_minutes}",
            flush=True,
        )
        logger.info(
            "%s best_path distance_meters=%s duration_minutes=%s",
            tool_name,
            distance_meters,
            duration_minutes,
        )

        return _build_route_payload(
            mode="walk",
            origin_coords=origin_coords,
            resolved_origin=resolved_origin,
            destination_coords=destination_coords,
            resolved_destination=resolved_destination,
            distance_meters=distance_meters,
            duration_minutes=duration_minutes,
            summary=f"从{resolved_origin}步行到{resolved_destination}约 {distance_meters} 米，预计 {duration_minutes} 分钟。",
        )
    except requests.Timeout:
        return "查询高德步行路线时请求超时，请稍后再试。"
    except requests.RequestException as exc:
        return f"查询高德步行路线失败：{exc}"
    except ValueError as exc:
        return str(exc)
    except Exception as exc:  # pragma: no cover
        return f"查询高德步行路线时出现异常：{exc}"


@tool
def plan_cycling_route(origin: str, destination: str) -> str:
    """Plan a cycling route. origin and destination must be clean place names or exact route_token coordinates from search_poi."""

    tool_name = "plan_cycling_route"
    print(
        f"[amap_tools] {tool_name} called origin={origin!r} destination={destination!r}",
        flush=True,
    )
    logger.info("%s called origin=%r destination=%r", tool_name, origin, destination)

    try:
        (
            origin_coords,
            resolved_origin,
            destination_coords,
            resolved_destination,
        ) = _resolve_route_endpoints(origin, destination, tool_name)

        data = _amap_get_v4(
            "/v4/direction/bicycling",
            {"origin": origin_coords, "destination": destination_coords},
        )
        best_path = _extract_bicycling_path(data)
        if not best_path:
            return f"未能规划从“{resolved_origin}”到“{resolved_destination}”的骑行路线。"

        distance_meters = int(float(best_path.get("distance", 0)))
        duration_seconds = int(float(best_path.get("duration", 0)))
        duration_minutes = max(1, math.ceil(duration_seconds / 60))
        print(
            f"[amap_tools] {tool_name} best_path distance_meters={distance_meters} duration_minutes={duration_minutes}",
            flush=True,
        )
        logger.info(
            "%s best_path distance_meters=%s duration_minutes=%s",
            tool_name,
            distance_meters,
            duration_minutes,
        )

        return _build_route_payload(
            mode="bike",
            origin_coords=origin_coords,
            resolved_origin=resolved_origin,
            destination_coords=destination_coords,
            resolved_destination=resolved_destination,
            distance_meters=distance_meters,
            duration_minutes=duration_minutes,
            summary=f"从{resolved_origin}骑行到{resolved_destination}约 {distance_meters} 米，预计 {duration_minutes} 分钟。",
        )
    except requests.Timeout:
        return "查询高德骑行路线时请求超时，请稍后再试。"
    except requests.RequestException as exc:
        return f"查询高德骑行路线失败：{exc}"
    except ValueError as exc:
        return str(exc)
    except Exception as exc:  # pragma: no cover
        return f"查询高德骑行路线时出现异常：{exc}"


@tool
def plan_transit_route(origin: str, destination: str, city: str = "武汉") -> str:
    """Plan a transit route. origin and destination must be clean place names or exact route_token coordinates from search_poi; city defaults to 武汉."""

    tool_name = "plan_transit_route"
    print(
        f"[amap_tools] {tool_name} called origin={origin!r} destination={destination!r} city={city!r}",
        flush=True,
    )
    logger.info(
        "%s called origin=%r destination=%r city=%r",
        tool_name,
        origin,
        destination,
        city,
    )

    try:
        (
            origin_coords,
            resolved_origin,
            destination_coords,
            resolved_destination,
        ) = _resolve_route_endpoints(origin, destination, tool_name)

        data = _amap_get_v3(
            "/v3/direction/transit/integrated",
            {
                "origin": origin_coords,
                "destination": destination_coords,
                "city": city,
                "cityd": city,
                "extensions": "all",
                "strategy": 0,
                "nightflag": 0,
            },
        )
        transit = _extract_first_transit(data)
        if not transit:
            return f"未能规划从“{resolved_origin}”到“{resolved_destination}”的公交路线。"

        duration_seconds = int(float(transit.get("duration", 0)))
        duration_minutes = max(1, math.ceil(duration_seconds / 60))
        walking_distance_meters = int(float(transit.get("walking_distance", 0) or 0))
        segments = transit.get("segments") or []
        transit_distance_meters = _extract_transit_distance_meters(segments)
        distance_meters = int(float(transit.get("distance", 0) or 0))
        if distance_meters <= 0:
            distance_meters = walking_distance_meters + transit_distance_meters
        line_summary = _extract_transit_line_summary(segments)
        print(
            "[amap_tools] plan_transit_route best_path "
            f"distance_meters={distance_meters} duration_minutes={duration_minutes} "
            f"walking_distance_meters={walking_distance_meters} "
            f"transit_distance_meters={transit_distance_meters} line_summary={line_summary!r}",
            flush=True,
        )
        logger.info(
            "%s best_path distance_meters=%s duration_minutes=%s walking_distance_meters=%s transit_distance_meters=%s line_summary=%r",
            tool_name,
            distance_meters,
            duration_minutes,
            walking_distance_meters,
            transit_distance_meters,
            line_summary,
        )

        return _build_route_payload(
            mode="transit",
            origin_coords=origin_coords,
            resolved_origin=resolved_origin,
            destination_coords=destination_coords,
            resolved_destination=resolved_destination,
            distance_meters=distance_meters,
            duration_minutes=duration_minutes,
            summary=f"从{resolved_origin}乘公交/地铁到{resolved_destination}约 {distance_meters} 米，预计 {duration_minutes} 分钟。",
            extras={
                "city": city,
                "walking_distance_meters": walking_distance_meters,
                "transit_distance_meters": transit_distance_meters,
                "line_summary": line_summary,
            },
        )
    except requests.Timeout:
        return "查询高德公交路线时请求超时，请稍后再试。"
    except requests.RequestException as exc:
        return f"查询高德公交路线失败：{exc}"
    except ValueError as exc:
        return str(exc)
    except Exception as exc:  # pragma: no cover
        return f"查询高德公交路线时出现异常：{exc}"
