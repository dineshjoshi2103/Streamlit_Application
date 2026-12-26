import os
import unittest
from unittest.mock import Mock, patch

from tools.weather_tools import WeatherToolError, get_current_weather


class WeatherToolTests(unittest.TestCase):
    @patch.dict(os.environ, {"OPENWEATHER_API_KEY": "test-key"}, clear=True)
    @patch("tools.weather_tools.requests.get")
    def test_returns_current_weather_and_local_observation_time(self, mock_get):
        response = Mock()
        response.ok = True
        response.json.return_value = {
            "name": "Paris",
            "dt": 1_700_000_000,
            "timezone": 3600,
            "main": {
                "temp": 12.5,
                "feels_like": 11.0,
                "humidity": 70,
            },
            "weather": [{"description": "light rain"}],
        }
        mock_get.return_value = response

        result = get_current_weather(" Paris ")

        self.assertEqual(result["location"], "Paris")
        self.assertEqual(result["temperature_c"], 12.5)
        self.assertEqual(result["conditions"], "light rain")
        self.assertTrue(str(result["observed_at"]).endswith("+01:00"))
        self.assertEqual(mock_get.call_args.kwargs["params"]["q"], "Paris")

    def test_rejects_empty_city_without_requesting_api(self):
        with patch("tools.weather_tools.requests.get") as mock_get:
            with self.assertRaisesRegex(WeatherToolError, "non-empty city"):
                get_current_weather(" ")
            mock_get.assert_not_called()

    @patch.dict(os.environ, {"OPENWEATHER_API_KEY": "test-key"}, clear=True)
    @patch("tools.weather_tools.requests.get")
    def test_api_key_error_does_not_expose_key(self, mock_get):
        response = Mock()
        response.ok = False
        response.status_code = 401
        response.json.return_value = {"message": "Invalid API key"}
        mock_get.return_value = response

        with self.assertRaisesRegex(WeatherToolError, "API key was rejected") as error:
            get_current_weather("Paris")

        self.assertNotIn("test-key", str(error.exception))


if __name__ == "__main__":
    unittest.main()
