"""CLI entry adapter: shares authoritative graph via get_qa_graph (Plan D13/D23)."""

from __future__ import annotations

import asyncio
import os
import uuid

from langchain_core.messages import AIMessage, HumanMessage

from graph.print_messages import pretty_print_messages
from graph.qa_graph import get_qa_graph
from utils.checkpointer_factory import (
    CheckpointerFatalError,
    ResumeConflictError,
    SessionExpiredError,
    assert_not_expired,
    ensure_session_id,
    resume_lock,
    touch,
)
from utils.embeddings_utils import image_to_base64
from utils.langfuse_tracing import end_qa_trace, get_tracer, start_qa_trace
from utils.log_utils import log
from utils.long_term_memory import write_long_term
from utils.path_jail import PathJailError
from utils.qa_entry import run_qa_guarded_async
from utils.settings import (
    ConfigMissingError,
    get_settings,
    require_embedding_keys,
    require_llm_keys,
    require_milvus,
    require_search_keys,
    safe_error_message,
)

graph = get_qa_graph()

session_id = str(uuid.uuid4())

config = {
    "configurable": {
        "user_name": "ZS",
        "tenant_id": "default",
        "thread_id": session_id,
    }
}


def update_state(user_answer, config):
    """在工作流外面的普通函数中，让人工介入"""
    if user_answer == "approve":
        new_message = "approve"
    else:
        new_message = "rejected"
    graph.update_state(
        config=config,
        values={"human_answer": new_message},
    )


def _ensure_qa_config() -> None:
    require_llm_keys()
    settings = get_settings()
    if settings.enable_multimodal:
        require_embedding_keys(settings)
    require_milvus(settings)
    if settings.enable_web_search:
        require_search_keys(settings)


async def execute_graph(user_input: str) -> str:
    """ 执行工作流的函数"""
    user_id = config["configurable"].get("user_name", "ZS")
    tenant_id = config["configurable"].get("tenant_id")
    from utils.tenant_context import scoped_user_id

    if tenant_id:
        try:
            config["configurable"]["scoped_user"] = scoped_user_id(str(tenant_id), str(user_id))
        except Exception:
            config["configurable"]["scoped_user"] = None

    async def _run() -> str:
        result = ""
        try:
            _ensure_qa_config()
        except ConfigMissingError as e:
            return safe_error_message(e)

        ensure_session_id(config["configurable"])
        thread_id = config["configurable"]["thread_id"]

        tracer = get_tracer()
        start_qa_trace(tracer, configurable=config.get("configurable"))
        try:
            try:
                current_state = graph.get_state(config)
                if current_state.next:
                    assert_not_expired(thread_id)
                    with resume_lock(thread_id):
                        update_state(user_input, config)
                        async for chunk in graph.astream(None, config, stream_mode="values"):
                            pretty_print_messages(chunk, last_message=True)
                    touch(thread_id)
                else:
                    image_base64 = None
                    text = None
                    try:
                        if "&" in user_input:
                            text = user_input.split("&")[0]
                            image = user_input.split("&")[1]
                            if image and os.path.isfile(image):
                                image_base64 = {
                                    "type": "image_url",
                                    "image_url": {"url": image_to_base64(image)[0]},
                                }
                        elif os.path.isfile(user_input):
                            image_base64 = {
                                "type": "image_url",
                                "image_url": {"url": image_to_base64(user_input)[0]},
                            }
                        else:
                            text = user_input
                    except PathJailError as e:
                        log.warning(f"PathJailError: {e.code}")
                        return e.user_message

                    message = HumanMessage(content=[])
                    if text:
                        message.content.append({"type": "text", "text": text})
                    if image_base64:
                        message.content.append(image_base64)
                    async for chunk in graph.astream(
                        {"messages": [message]}, config, stream_mode="values"
                    ):
                        pretty_print_messages(chunk, last_message=True)

                current_state = graph.get_state(config)
                if current_state.next:
                    touch(thread_id)
                    from utils.qa_audit import emit

                    emit(
                        "human_interrupt",
                        tenant_id=config["configurable"].get("tenant_id"),
                        result="interrupt",
                    )
                    result = (
                        "由于系统自我评估后，发现AI的回复不是非常准确，您是否 认可以下输出？\n "
                        "如果认可，请输入“approve”，否则请输入“rejected”，系统将会重新生成回复！"
                    )
                else:
                    mess = current_state.values.get("messages", [])
                    if mess and isinstance(mess[-1], AIMessage):
                        log.info("开始写入长期记忆:")
                        content = mess[-1].content
                        if not isinstance(content, str):
                            content = str(content)
                        mem_user = config["configurable"].get("scoped_user") or current_state.values.get(
                            "user", "ZS"
                        )
                        write_long_term(
                            text=content,
                            user=mem_user,
                            state=dict(current_state.values),
                            session_id=str(thread_id) if thread_id else None,
                        )
                        touch(thread_id)
                return result
            except SessionExpiredError as e:
                return e.user_message
            except ResumeConflictError as e:
                return e.user_message
            except CheckpointerFatalError as e:
                return e.user_message
        finally:
            end_qa_trace(tracer)

    modality = "multimodal" if "&" in user_input else "text"
    return await run_qa_guarded_async(
        user_id,
        _run,
        tenant_id=tenant_id,
        query=user_input,
        modality=modality,
    )


async def main():
    while True:
        user_input = input("用户输入(文本和图片用&隔开)：")
        if user_input.lower() in ["exit", "quit", "退出"]:
            break

        res = await execute_graph(user_input)
        if res:
            print("AI: ", res)


if __name__ == "__main__":
    asyncio.run(main())
