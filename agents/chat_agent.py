"""General chat agent with automatically selected weather lookup."""

import json
from typing import Any

from tools.weather_tools import WeatherToolError, get_current_weather


MAX_TOOL_ROUNDS = 4
WEATHER_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "get_current_weather",
        "description": (
            "Get live current weather for a named city. Use this whenever the "
            "user asks about current weather or conditions; do not guess. "
            "Ask the user for a city first if the location is unclear."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "city": {
                    "type": "string",
                    "description": "City to look up, for example Paris or Tokyo.",
                }
            },
            "required": ["city"],
            "additionalProperties": False,
        },
    },
}


def _dispatch_weather_tool(name: str, raw_arguments: str) -> object:
    if name != "get_current_weather":
        raise ValueError("The model requested an unknown tool: {}".format(name))

    try:
        arguments = json.loads(raw_arguments or "{}")
    except json.JSONDecodeError as error:
        raise ValueError("The tool arguments were not valid JSON.") from error
    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments must be a JSON object.")

    unknown_arguments = set(arguments) - {"city"}
    if unknown_arguments:
        raise ValueError(
            "Unsupported weather tool arguments: {}.".format(
                ", ".join(sorted(unknown_arguments))
            )
        )
    city = arguments.get("city")
    if not isinstance(city, str):
        raise ValueError("The weather tool city argument must be a string.")

    return get_current_weather(city)


def run_chat(
    question: str,
    api_key: str,
    model: str,
    history: list[dict[str, object]],
    client: Any = None,
) -> tuple[str, list[str]]:
    """Answer a normal chat turn, calling the weather tool when relevant."""
    if client is None:
        from groq import Groq

        client = Groq(api_key=api_key)

    messages = [
        {
            "role": "system",
            "content": (
                "You are a helpful assistant. For questions about current "
                "weather, use the weather tool and report its observation time. "
                "Never invent current conditions. Ask for a city if needed."
            ),
        },
        *[
            {"role": message["role"], "content": message["content"]}
            for message in history
        ],
        {"role": "user", "content": question},
    ]
    tools_used = []

    for _ in range(MAX_TOOL_ROUNDS):
        request = {
            "model": model,
            "messages": messages,
            "max_completion_tokens": 1200,
            "tools": [WEATHER_TOOL_SCHEMA],
            "tool_choice": "auto",
        }
        if model.startswith("openai/gpt-oss"):
            request["reasoning_effort"] = "low"

        response = client.chat.completions.create(**request)
        message = response.choices[0].message
        tool_calls = message.tool_calls or []
        if not tool_calls:
            answer = message.content or ""
            if not answer.strip():
                raise RuntimeError("The chat agent returned an empty answer.")
            return answer, tools_used

        messages.append(
            {
                "role": "assistant",
                "content": message.content,
                "tool_calls": [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.function.name,
                            "arguments": call.function.arguments,
                        },
                    }
                    for call in tool_calls
                ],
            }
        )
        for call in tool_calls:
            name = call.function.name
            tools_used.append(name)
            try:
                result = _dispatch_weather_tool(
                    name, call.function.arguments or "{}"
                )
            except (ValueError, WeatherToolError) as error:
                result = {"error": str(error)}
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "name": name,
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

    raise RuntimeError(
        "The chat agent reached the {}-round tool-call limit without a final answer."
        .format(MAX_TOOL_ROUNDS)
    )
