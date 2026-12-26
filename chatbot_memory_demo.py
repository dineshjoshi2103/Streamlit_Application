"""A single chat interface for teaching prompt agents, tools, and skills."""

import os
import re
import time
import uuid

import streamlit as st
from dotenv import load_dotenv
from groq import GroqError
from streamlit.runtime.uploaded_file_manager import UploadedFile

from agents.chat_agent import run_chat
from agents.log_analysis_agent import run_log_analysis


load_dotenv()

DEFAULT_MODEL = "openai/gpt-oss-120b"
AGENT_MENTION = "@log-analyst"
MAX_LOG_CHARS = 100_000


def _new_conversation() -> str:
    conversation_id = uuid.uuid4().hex
    st.session_state["conversations"][conversation_id] = {
        "title": "New chat",
        "updated_at": time.time_ns(),
        "messages": [],
    }
    st.session_state["active_conversation_id"] = conversation_id
    return conversation_id


def _conversation_title(question: str, filenames: list[str]) -> str:
    title = re.sub(r"@log-analyst\b", "", question, flags=re.IGNORECASE).strip()
    if not title and filenames:
        title = filenames[0]
    if not title:
        title = "New chat"
    title = " ".join(title.split())
    return title if len(title) <= 38 else title[:35].rstrip() + "..."


def _initialize_conversations() -> None:
    if "conversations" not in st.session_state:
        previous_history = st.session_state.pop("chat_history", [])
        st.session_state["conversations"] = {}
    else:
        previous_history = []

    if previous_history:
        conversation_id = uuid.uuid4().hex
        first_user_message = next(
            (message["content"] for message in previous_history if message["role"] == "user"),
            "",
        )
        st.session_state["conversations"][conversation_id] = {
            "title": _conversation_title(first_user_message, []),
            "updated_at": time.time_ns(),
            "messages": previous_history,
        }
        st.session_state["active_conversation_id"] = conversation_id
    elif not st.session_state["conversations"]:
        _new_conversation()
    elif st.session_state.get("active_conversation_id") not in st.session_state["conversations"]:
        latest_id = max(
            st.session_state["conversations"],
            key=lambda key: st.session_state["conversations"][key]["updated_at"],
        )
        st.session_state["active_conversation_id"] = latest_id


def _read_chat_files(files: list[UploadedFile]) -> tuple[str, list[str], bool]:
    file_contents = []
    filenames = []
    for uploaded_file in files:
        filename = uploaded_file.name
        content = uploaded_file.getvalue().decode("utf-8-sig")
        filenames.append(filename)
        file_contents.append("### {}\n{}".format(filename, content))

    combined = "\n\n".join(file_contents)
    truncated = len(combined) > MAX_LOG_CHARS
    if truncated:
        combined = combined[:MAX_LOG_CHARS]
        combined += "\n\n[Input truncated for this classroom demo.]"
    return combined, filenames, truncated


def _render_chat_history() -> None:
    active_id = st.session_state["active_conversation_id"]
    messages = st.session_state["conversations"][active_id]["messages"]
    for message in messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message.get("files"):
                st.caption("Attached: {}".format(", ".join(message["files"])))
            if message.get("tools_used"):
                st.caption(
                    "Tools used for this answer: {}".format(
                        ", ".join(message["tools_used"])
                    )
                )


def main() -> None:
    st.set_page_config(page_title="ChatGPT Mimic", page_icon="💬")
    _initialize_conversations()
    api_key = os.environ.get("GROQ_API_KEY", "")
    model = DEFAULT_MODEL

    with st.sidebar:
        st.title("ChatGPT Mimic")
        if st.button("New chat", use_container_width=True):
            _new_conversation()
            st.rerun()

        conversations = sorted(
            (
                (conversation_id, conversation)
                for conversation_id, conversation in st.session_state["conversations"].items()
                if conversation["messages"]
            ),
            key=lambda item: item[1]["updated_at"],
            reverse=True,
        )
        for conversation_id, conversation in conversations:
            if st.button(
                conversation["title"],
                key="conversation_{}".format(conversation_id),
                type=(
                    "primary"
                    if conversation_id == st.session_state["active_conversation_id"]
                    else "secondary"
                ),
                use_container_width=True,
            ):
                st.session_state["active_conversation_id"] = conversation_id
                st.rerun()

    _render_chat_history()

    chat_input = st.chat_input(
        "Message...",
        accept_file=True,
        file_type=["log", "txt"],
        max_upload_size=2,
    )
    if chat_input is None:
        return

    question = chat_input.text.strip()
    original_question = question
    uploaded_files = chat_input.files
    if not question and not uploaded_files:
        return
    if not api_key:
        st.error("Set GROQ_API_KEY in the environment or in a .env file.")
        return
    if not model:
        st.error("Set DEFAULT_MODEL in chatbot_memory_demo.py.")
        return

    if not question:
        question = "Please analyze the attached log file."
    is_agent_request = re.search(
        r"@log-analyst\b", question, flags=re.IGNORECASE
    ) is not None
    agent_request = re.sub(
        r"@log-analyst\b", "", question, flags=re.IGNORECASE
    ).strip()
    if is_agent_request and not agent_request:
        agent_request = "Analyze the attached log file and explain the important findings."

    try:
        attached_logs, filenames, truncated = _read_chat_files(uploaded_files)
    except UnicodeDecodeError as error:
        st.error("Could not read the attached file as UTF-8 text: {}".format(error))
        return

    if truncated:
        attached_logs += "\n\n[Only the first {:,} characters were included.]".format(
            MAX_LOG_CHARS
        )

    try:
        with st.spinner("Thinking..."):
            tools_used = []
            if is_agent_request:
                result = run_log_analysis(
                    log_text=attached_logs,
                    user_request=agent_request,
                    api_key=api_key,
                    model=model,
                )
                answer = result["summary"]
                tools_used = list(result["tool_results"])
            else:
                active_id = st.session_state["active_conversation_id"]
                history = st.session_state["conversations"][active_id]["messages"]
                chat_question = question
                if attached_logs:
                    chat_question += (
                        "\n\nAttached log file contents:\n{}".format(attached_logs)
                    )
                answer, tools_used = run_chat(
                    question=chat_question,
                    api_key=api_key,
                    model=model,
                    history=history,
                )
    except GroqError as error:
        st.error("Groq request failed: {}".format(error))
        return
    except (RuntimeError, ValueError) as error:
        st.error("Agent failed: {}".format(error))
        return

    if not answer.strip():
        st.warning("The model returned an empty answer. Try another message.")
        return

    active_id = st.session_state["active_conversation_id"]
    conversation = st.session_state["conversations"][active_id]
    if not conversation["messages"]:
        conversation["title"] = _conversation_title(original_question, filenames)
    conversation["messages"].append(
        {"role": "user", "content": question, "files": filenames}
    )
    conversation["messages"].append(
        {"role": "assistant", "content": answer, "tools_used": tools_used}
    )
    conversation["updated_at"] = time.time_ns()
    st.rerun()


if __name__ == "__main__":
    main()
