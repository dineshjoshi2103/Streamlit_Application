"""Current-weather lookup backed by OpenWeatherMap."""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests


class WeatherToolError(RuntimeError):
    """A safe, user-facing weather lookup failure."""


def _get_api_key() -> str:
    api_key = os.getenv("OPENWEATHER_API_KEY")
    if api_key:
        return api_key

    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.is_file():
        raise WeatherToolError("OPENWEATHER_API_KEY is missing from .env.")

    for raw_line in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):]

        name, separator, value = line.partition("=")
        if separator and name.strip() == "OPENWEATHER_API_KEY":
            api_key = value.strip().strip("\"'")
            if api_key:
                return api_key

    raise WeatherToolError("OPENWEATHER_API_KEY is missing or empty in .env.")


def get_current_weather(city: str) -> dict[str, object]:
    """Fetch current conditions and the provider's observation time for a city."""
    if not isinstance(city, str) or not city.strip():
        raise WeatherToolError("A non-empty city is required.")

    city = city.strip()
    if len(city) > 100:
        raise WeatherToolError("City names must be 100 characters or fewer.")

    try:
        response = requests.get(
            "https://api.openweathermap.org/data/2.5/weather",
            params={
                "q": city,
                "appid": _get_api_key(),
                "units": "metric",
            },
            timeout=15,
        )
    except requests.RequestException as error:
        raise WeatherToolError(
            "Weather request failed ({}).".format(type(error).__name__)
        ) from None

    if not response.ok:
        try:
            body = response.json()
        except ValueError:
            body = {}
        detail = (
            body.get("message", "No details provided")
            if isinstance(body, dict)
            else "No details provided"
        )
        if not isinstance(detail, str):
            detail = "No details provided"
        if response.status_code == 401:
            detail = "The API key was rejected; check that it is active."
        elif api_key in detail:
            detail = detail.replace(api_key, "[redacted]")
        raise WeatherToolError(
            "OpenWeatherMap returned HTTP {}: {}".format(
                response.status_code, detail
            )
        )

    try:
        weather = response.json()
        city_timezone = timezone(timedelta(seconds=int(weather["timezone"])))
        observed_at = datetime.fromtimestamp(
            int(weather["dt"]), tz=timezone.utc
        ).astimezone(city_timezone)
        return {
            "location": weather["name"],
            "observed_at": observed_at.isoformat(),
            "temperature_c": float(weather["main"]["temp"]),
            "feels_like_c": float(weather["main"]["feels_like"]),
            "humidity_percent": int(weather["main"]["humidity"]),
            "conditions": weather["weather"][0]["description"],
        }
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise WeatherToolError(
            "OpenWeatherMap returned an unexpected response ({}).".format(
                type(error).__name__
            )
        ) from None
