import io
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional, Tuple, Union
import pandas as pd

from app.config import settings
from app.schemas.observations import FetchResult, FireRecord, SourceMeta
from app.services.cache import get_cached_data, set_cached_data
from app.services.common import build_source_meta, is_valid_coordinate, parse_utc_datetime, safe_http_get
from app.services.mock_data import get_mock_fires


def normalize_confidence(conf_val: Any, source_name: str) -> Tuple[str, Any]:
    """
    Normalize raw FIRMS confidence rating to 'low' | 'nominal' | 'high'.
    Returns (normalized_confidence, raw_confidence).
    """
    raw_val = conf_val
    if conf_val is None or (isinstance(conf_val, float) and pd.isna(conf_val)):
        return "nominal", None

    conf_str = str(conf_val).strip().lower()

    # VIIRS format: 'l', 'n', 'h' or 'low', 'nominal', 'high'
    if conf_str in ("l", "low"):
        return "low", raw_val
    if conf_str in ("n", "nominal"):
        return "nominal", raw_val
    if conf_str in ("h", "high"):
        return "high", raw_val

    # MODIS format: numeric 0 - 100
    try:
        num = float(conf_str)
        if num < 30.0:
            return "low", raw_val
        elif num <= 80.0:
            return "nominal", raw_val
        else:
            return "high", raw_val
    except ValueError:
        pass

    return "nominal", raw_val


def parse_firms_datetime(acq_date: str, acq_time: Union[str, int]) -> Optional[datetime]:
    """
    Combine FIRMS acq_date ('YYYY-MM-DD') and acq_time ('HHMM' or int e.g. 530)
    into a timezone-aware UTC datetime.
    """
    try:
        date_str = str(acq_date).strip()
        time_str = str(acq_time).strip().zfill(4)  # e.g., '530' -> '0530'
        if len(time_str) > 4:
            time_str = time_str[:4]
            
        iso_str = f"{date_str}T{time_str[:2]}:{time_str[2:]}:00+00:00"
        return datetime.fromisoformat(iso_str)
    except Exception:
        return None


def get_fires(
    bbox: Tuple[float, float, float, float] = (68.0, 6.0, 98.0, 36.0),
    days: int = 1,
    source: Union[str, List[str]] = "VIIRS_NOAA20_NRT",
) -> FetchResult[FireRecord]:
    """
    Fetch satellite fire detections from NASA FIRMS API.
    
    Args:
        bbox: (west, south, east, north) bounding box tuple.
        days: Number of trailing days to retrieve. The FIRMS area API hard-caps
              a single request at 5 days (DAY_RANGE 1..5), so larger values are
              transparently chunked into 5-day blocks using the DATE parameter.
        source: Single source string or list of source strings 
                (e.g., 'VIIRS_NOAA20_NRT', 'VIIRS_SNPP_NRT', 'MODIS_NRT').
                
    Returns:
        FetchResult[FireRecord] envelope. Never raises exceptions to caller.
    """
    fetched_at = datetime.now(timezone.utc)

    # 1. Check Mock Mode
    if settings.USE_MOCK_DATA:
        return get_mock_fires(bbox=bbox, days=days)

    # 2. Check FIRMS MAP_KEY
    map_key = settings.FIRMS_MAP_KEY
    if not map_key:
        cache_key = f"firms_{bbox}_{days}_{source}"
        cached_dict = get_cached_data(cache_key, settings.CACHE_TTL_FIRE_SEC)
        if cached_dict:
            res = FetchResult[FireRecord].model_validate(cached_dict)
            res.meta.status = "cached"
            res.meta.warnings.append("FIRMS_MAP_KEY not set. Serving cached fire data.")
            return res

        meta = build_source_meta(
            source="NASA_FIRMS",
            fetched_at=fetched_at,
            status="unavailable",
            observation_times=[],
            error="FIRMS_MAP_KEY is missing. Set FIRMS_MAP_KEY in environment or enable USE_MOCK_DATA=true.",
        )
        return FetchResult[FireRecord](records=[], meta=meta)

    # Normalize sources input
    if isinstance(source, str):
        sources = [s.strip() for s in source.split(",") if s.strip()]
    else:
        sources = source

    # FIRMS area API hard-caps DAY_RANGE at 5 days per request (1..5).
    west, south, east, north = bbox
    bbox_str = f"{west:.4f},{south:.4f},{east:.4f},{north:.4f}"

    cache_key = f"firms_{bbox_str}_{days}_{','.join(sources)}"

    all_records: List[FireRecord] = []
    dropped_count = 0
    warnings: List[str] = []
    errors: List[str] = []

    # Step through the requested window in <=5-day blocks. Without a DATE the
    # API returns TODAY .. TODAY-(span-1); with DATE it returns DATE..DATE+(span-1).
    from datetime import date, timedelta
    end_date = date.today()
    start_date = end_date - timedelta(days=max(0, days - 1))
    blocks: List[Tuple[int, str]] = []
    cursor = start_date
    while cursor <= end_date:
        span = min(5, (end_date - cursor).days + 1)
        blocks.append((span, cursor.isoformat()))
        cursor = cursor + timedelta(days=span)

    for src in sources:
        for span, blk_date in blocks:
            url = (
                f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/"
                f"{map_key}/{src}/{bbox_str}/{span}/{blk_date}"
            )
            resp, error_msg = safe_http_get(url)

            if error_msg or resp is None or resp.status_code != 200:
                err = f"Failed to fetch {src} (span={span}, date={blk_date}): {error_msg}"
                errors.append(err)
                warnings.append(err)
                continue

            csv_text = resp.text.strip()
            if not csv_text or csv_text.startswith("Invalid") or ("MAP_KEY" in csv_text and "not valid" in csv_text):
                err = f"FIRMS API Error response for {src}: {csv_text[:150]}"
                errors.append(err)
                warnings.append(err)
                continue

            try:
                df = pd.read_csv(io.StringIO(csv_text))
                if df.empty:
                    continue

                for _, row in df.iterrows():
                    lat = row.get("latitude")
                    lon = row.get("longitude")

                    if not is_valid_coordinate(lat, lon):
                        dropped_count += 1
                        continue

                    acq_date = row.get("acq_date")
                    acq_time = row.get("acq_time")
                    obs_time = parse_firms_datetime(acq_date, acq_time)

                    if not obs_time:
                        dropped_count += 1
                        continue

                    # FRP
                    frp_val = row.get("frp")
                    if pd.isna(frp_val):
                        frp = None
                    else:
                        try:
                            frp = float(frp_val)
                        except ValueError:
                            frp = None

                    # Confidence
                    raw_conf = row.get("confidence")
                    conf_norm, conf_raw = normalize_confidence(raw_conf, src)

                    sat = str(row.get("satellite")) if pd.notna(row.get("satellite")) else None
                    inst = str(row.get("instrument")) if pd.notna(row.get("instrument")) else None
                    dn = str(row.get("daynight")) if pd.notna(row.get("daynight")) else None

                    raw_dict = row.to_dict()
                    # Clean NaNs in raw_dict for JSON serialization
                    cleaned_raw = {k: (None if pd.isna(v) else v) for k, v in raw_dict.items()}

                    rec = FireRecord(
                        source=f"NASA_FIRMS_{src}",
                        latitude=float(lat),
                        longitude=float(lon),
                        observation_time=obs_time,
                        frp=frp,
                        confidence=conf_norm,
                        confidence_raw=conf_raw,
                        satellite=sat,
                        instrument=inst,
                        daynight=dn,
                        raw=cleaned_raw,
                    )
                    all_records.append(rec)

            except Exception as ex:
                err = f"Error parsing CSV for {src} (span={span}, date={blk_date}): {str(ex)}"
                errors.append(err)
                warnings.append(err)

    # 3. If records retrieved, cache and return live/delayed
    if all_records or not errors:
        obs_times = [r.observation_time for r in all_records]
        meta = build_source_meta(
            source="NASA_FIRMS",
            fetched_at=fetched_at,
            status="live",
            observation_times=obs_times,
            dropped_count=dropped_count,
            warnings=warnings,
            delay_threshold_hours=settings.FIRE_DELAY_THRESHOLD_HOURS,
        )
        result = FetchResult[FireRecord](records=all_records, meta=meta)
        set_cached_data(cache_key, result.model_dump(mode="json"))
        return result

    # 4. If fetch failed, check disk/memory cache fallback
    cached_dict = get_cached_data(cache_key, settings.CACHE_TTL_FIRE_SEC)
    if cached_dict:
        try:
            cached_res = FetchResult[FireRecord].model_validate(cached_dict)
            cached_res.meta.status = "cached"
            cached_res.meta.warnings.extend(warnings)
            cached_res.meta.warnings.append("Live request failed. Serving cached fire data.")
            return cached_res
        except Exception:
            pass

    # 5. Return status="unavailable"
    meta = build_source_meta(
        source="NASA_FIRMS",
        fetched_at=fetched_at,
        status="unavailable",
        observation_times=[],
        dropped_count=dropped_count,
        warnings=warnings,
        error="; ".join(errors) if errors else "Failed to fetch FIRMS fire data",
    )
    return FetchResult[FireRecord](records=[], meta=meta)
