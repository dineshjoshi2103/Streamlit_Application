import unittest
from types import SimpleNamespace
from unittest.mock import patch

from agents.chat_agent import run_chat


class FakeCompletions:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []

    def create(self, **request):
        self.requests.append(request)
        return next(self.responses)


class ChatAgentTests(unittest.TestCase):
    def test_automatically_calls_weather_tool_and_returns_final_answer(self):
        tool_call = SimpleNamespace(
            id="call-1",
            function=SimpleNamespace(
                name="get_current_weather",
                arguments='{"city": "Paris"}',
            ),
        )
        tool_response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=None, tool_calls=[tool_call])
                )
            ]
        )
        final_response = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content="Paris is 12.5 C with light rain.",
                        tool_calls=None,
                    )
                )
            ]
        )
        completions = FakeCompletions([tool_response, final_response])
        client = SimpleNamespace(
            chat=SimpleNamespace(completions=completions)
        )

        with patch(
            "agents.chat_agent.get_current_weather",
            return_value={
                "location": "Paris",
                "temperature_c": 12.5,
                "conditions": "light rain",
            },
        ) as get_weather:
            answer, tools_used = run_chat(
                question="What's the current weather in Paris?",
                api_key="not-used-with-injected-client",
                model="test-model",
                history=[],
                client=client,
            )

        self.assertIn("12.5", answer)
        self.assertEqual(tools_used, ["get_current_weather"])
        get_weather.assert_called_once_with("Paris")
        self.assertEqual(
            completions.requests[0]["tool_choice"],
            "auto",
        )
        self.assertEqual(
            completions.requests[1]["messages"][-1]["role"],
            "tool",
        )


if __name__ == "__main__":
    unittest.main()
