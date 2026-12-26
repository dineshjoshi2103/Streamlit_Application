import argparse

from tools.weather_tools import get_current_weather


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch current weather.")
    parser.add_argument("city", nargs="?", default="Pune")
    city = parser.parse_args().city
    weather = get_current_weather(city)

    print(f"Location: {weather['location']}")
    print(f"Observed at: {weather['observed_at']}")
    print(f"Temperature: {weather['temperature_c']} deg C")
    print(f"Feels like: {weather['feels_like_c']} deg C")
    print(f"Humidity: {weather['humidity_percent']}%")
    print(f"Conditions: {weather['conditions']}")


if __name__ == "__main__":
    main()
