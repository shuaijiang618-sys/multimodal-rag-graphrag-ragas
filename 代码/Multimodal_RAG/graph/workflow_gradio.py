"""Gradio entry adapter: shares authoritative graph via get_qa_graph (Plan D14/D23)."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from typing import Dict, List

import gradio as gr
from gradio import ChatMessage
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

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
from utils.qa_entry import (
    DEP_UNAVAILABLE_USER_MESSAGE,
    admit_or_reject,
)
from utils.resilient_call import DependencyExhaustedError, DependencyTimeoutError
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

def _stage_upload_into_allowed_dir(src_path: str) -> str:
    """Copy Gradio temp file into RAG_UPLOAD_DIR / RAG_IMAGES_DIR before read (Plan D4)."""
    settings = get_settings()
    dest_dir = settings.upload_dir_path()
    if dest_dir is None:
        raise PathJailError("roots_empty")
    dest_dir.mkdir(parents=True, exist_ok=True)
    src = Path(src_path)
    dest = dest_dir / f"{uuid.uuid4().hex}_{src.name}"
    shutil.copy2(src, dest)
    return str(dest)

session_id = str(uuid.uuid4())

# 配置参数，包含乘客ID和线程ID
config = {
    "configurable": {
        "user_name": "ZS",
        "tenant_id": "default",
        # 检查点由session_id访问
        "thread_id": session_id,
    }
}


def update_state(user_answer, config):
    """在工作流外面的普通函数中，让人工介入"""
    if user_answer == 'approve':
        new_message = "approve"
    else:
        new_message = "rejected"
    # 把人为输入的，存入图的state中
    graph.update_state(
        config=config,
        values={'human_answer': new_message}
    )


#
# async def execute_graph(user_input: str) -> str:
#     """ 执行工作流的函数"""
#     result = ''  # AI助手的最后一条消息
#     current_state = graph.get_state(config)  # 得到实时的状态（短期上下文）
#     if current_state.next:  # 出现了工作流的中断
#         # 通过提供关于请求的更改/改变主意的指示来满足图的继续执行
#         update_state(user_input, config)
#         # 恢复执行工作流
#         async for chunk in graph.astream(None, config, stream_mode='values'):
#             pretty_print_messages(chunk, last_message=True)
#
#         return result
#     else:
#         image_base64 = None
#         text = None
#         if '&' in user_input:
#             text = user_input.split('&')[0]
#             image = user_input.split('&')[1]
#             if image and os.path.isfile(image):
#                 image_base64 = {
#                     "type": "image_url",
#                     "image_url": {"url": image_to_base64(image)[0]},
#                 }
#         elif os.path.isfile(user_input):
#             image_base64 = {
#                 "type": "image_url",
#                 "image_url": {"url": image_to_base64(user_input)[0]},
#             }
#         else:
#             text = user_input
#
#         message = HumanMessage(
#             content=[
#             ]
#         )
#         if text:
#             message.content.append({"type": "text", "text": text})
#         if image_base64:
#             message.content.append(image_base64)
#         async for chunk in graph.astream({'messages': [message]}, config, stream_mode='values'):
#             pretty_print_messages(chunk, last_message=True)
#
#
#     current_state = graph.get_state(config)
#     if current_state.next:  # 出现了工作流的中断
#         output = ("由于系统自我评估后，发现AI的回复不是非常准确，您是否 认可以下输出？\n "
#                   "如果认可，请输入“approve”，否则请输入“rejected”，系统将会重新生成回复！")
#         result = output
#     else:
#         # 异步写入响应到Milvus（把当前工作流执行后的最终结果，保存到上下文的向量数据库中）
#         mess = current_state.values.get('messages', [])
#         if mess:
#             if isinstance(mess[-1], AIMessage):
#                 log.info(f"开始写入Milvus:")
#                 # 异步写入Milvus
#                 task = asyncio.create_task(  # 创建一个多线程异步任务
#                     get_milvus_writer().async_insert(
#                         context_text=mess[-1].content,
#                         user=current_state.values.get('user', 'ZS'),
#                         message_type="AIMessage"
#                     )
#                 )
#
#     return result


def transcribe_image(image_path):
    """
    将任意格式的图片转换为base64编码的data URL
    :param image_path: 图片路径（须已落入允许目录或经 _stage_upload_into_allowed_dir）
    :return: 包含base64编码的字典
    """
    api_img, _ = image_to_base64(image_path)
    return {
        "type": "image_url",
        "image_url": {
            "url": api_img,
            "detail": 'low'
        }
    }


def get_last_user_after_assistant(history):
    """反向遍历找到最后一个assistant的位置,并返回后面的所有user消息"""
    if not history:
        return None
    if history[-1]["role"] == "assistant":
        return None

    last_assistant_idx = -1
    for i in range(len(history) - 1, -1, -1):
        if history[i]["role"] == "assistant":
            last_assistant_idx = i
            break

    # 如果没有找到assistant
    if last_assistant_idx == -1:
        return history
    else:
        # 从assistant位置向后查找第一个user
        return history[last_assistant_idx + 1:]


# 定义处理提交事件的函数
def add_message(history, user_input):
    """将用户输入的消息添加到聊天记录中"""
    if user_input['text'] is not None:  # 文本消息
        history.append({'role': 'user', "content": user_input['text']})

    for m in user_input['files']:
        print(m)
        history.append({'role': 'user', "content": {'path': m}})

    # 返回更新后的聊天历史记录和一个清空且不可交互的输入框
    return history, gr.MultimodalTextbox(value=None, interactive=False)


def _ensure_qa_config() -> None:
    require_llm_keys()
    settings = get_settings()
    if settings.enable_multimodal:
        require_embedding_keys(settings)
    require_milvus(settings)
    if settings.enable_web_search:
        require_search_keys(settings)


async def submit_llm(history: List[Dict]):
    """把用户的输入，提到大模型中"""
    try:
        _ensure_qa_config()
    except ConfigMissingError as e:
        history.append({"role": "assistant", "content": safe_error_message(e)})
        yield history
        return

    user_id = config["configurable"].get("user_name", "ZS")
    tenant_id = config["configurable"].get("tenant_id")
    from utils.settings import get_settings as _get_mw_settings
    from utils.tenant_context import (
        MSG_TENANT_REJECTED,
        TenantRejectedError,
        scoped_user_id,
        validate_tenant_id,
        set_request_context,
        reset_request_context,
    )
    from utils.qa_audit import emit as mw_emit
    from utils.qa_cache import get_qa_cache
    import uuid as _uuid

    mw_s = _get_mw_settings()
    if mw_s.mw_tenant_required:
        try:
            tenant_id = validate_tenant_id(tenant_id)
        except TenantRejectedError:
            history.append({"role": "assistant", "content": MSG_TENANT_REJECTED})
            yield history
            return
    if tenant_id:
        config["configurable"]["tenant_id"] = tenant_id
        config["configurable"]["scoped_user"] = scoped_user_id(str(tenant_id), str(user_id))

    query_text = ""
    try:
        for m in reversed(history or []):
            if isinstance(m, dict) and m.get("role") == "user":
                c = m.get("content")
                if isinstance(c, str):
                    query_text = c
                break
    except Exception:
        query_text = ""

    req_id = _uuid.uuid4().hex
    ctx_tokens = set_request_context(tenant_id, req_id)
    mw_emit("qa_start", tenant_id=tenant_id, result="ok", request_id=req_id)

    if mw_s.mw_cache_enabled and tenant_id and query_text:
        cached = get_qa_cache().get(str(tenant_id), str(user_id), "text", query_text)
        if cached is not None:
            mw_emit("cache_hit", tenant_id=tenant_id, result="hit", request_id=req_id)
            mw_emit("qa_end", tenant_id=tenant_id, result="cache_hit", request_id=req_id)
            history.append({"role": "assistant", "content": cached})
            yield history
            reset_request_context(ctx_tokens)
            return
        mw_emit("cache_miss", tenant_id=tenant_id, result="miss", request_id=req_id)

    ticket_or_msg = admit_or_reject(user_id)
    if isinstance(ticket_or_msg, str):
        mw_emit("qa_end", tenant_id=tenant_id, result="rate_limited", request_id=req_id)
        history.append({"role": "assistant", "content": ticket_or_msg})
        yield history
        reset_request_context(ctx_tokens)
        return
    ticket = ticket_or_msg

    ensure_session_id(config["configurable"])
    thread_id = config["configurable"]["thread_id"]

    tracer = get_tracer()
    start_qa_trace(tracer, configurable=config.get("configurable"))
    try:
        try:
            user_input_messages = get_last_user_after_assistant(history)
            log.info(user_input_messages)

            content = []  # 把整个用户输入的消息暂存

            if user_input_messages:
                try:
                    for x in user_input_messages:
                        if isinstance(x['content'], str):  # 文本消息
                            content.append({'type': 'text', 'text': x['content']})
                        elif isinstance(x['content'], tuple):  # 多媒体输入消息
                            file_path = x['content'][0]  # Gradio 临时路径
                            if file_path.endswith(".jpg") or file_path.endswith(".png") or file_path.endswith(".jpeg"):
                                staged = _stage_upload_into_allowed_dir(file_path)
                                file_message = transcribe_image(staged)
                                content.append(file_message)
                        else:
                            pass
                except PathJailError as e:
                    log.warning(f"PathJailError: {e.code}")
                    history.append({"role": "assistant", "content": e.user_message})
                    yield history
                    return

            input_message = HumanMessage(content=content)

            full_response = ""  # 累积完整响应
            inputs = {'messages': [input_message]}
            current_state = graph.get_state(config)
            if current_state.next:
                assert_not_expired(thread_id)
                with resume_lock(thread_id):
                    user_input = history[-1]['content']
                    update_state(user_input, config)
                    inputs = None
                    async for chunk in graph.astream(
                            inputs,
                            config,
                            stream_mode=["messages", "updates"],
                    ):
                        if isinstance(chunk, tuple) and 'messages' in chunk:
                            for message in chunk[1]:
                                if isinstance(message, AIMessage) and message.content:
                                    full_response += message.content
                                    if history and isinstance(history[-1], ChatMessage) and 'title' not in history[
                                        -1].metadata:
                                        history[-1].content = full_response
                                    else:
                                        history.append(ChatMessage(role="assistant", content=message.content))
                                    yield history

                                elif isinstance(message, ToolMessage):
                                    tool_msg = f"🔧 调用工具: {message.name}\n{message.content}"
                                    history.append(ChatMessage(role="assistant", content=tool_msg,
                                                               metadata={"title": f"🛠️ Used tool {message.name}"}))
                                    yield history
                touch(thread_id)
            else:
                async for chunk in graph.astream(
                        inputs,
                        config,
                        stream_mode=["messages", "updates"],
                ):
                    if isinstance(chunk, tuple) and 'messages' in chunk:
                        for message in chunk[1]:
                            if isinstance(message, AIMessage) and message.content:
                                full_response += message.content
                                if history and isinstance(history[-1], ChatMessage) and 'title' not in history[
                                    -1].metadata:
                                    history[-1].content = full_response
                                else:
                                    history.append(ChatMessage(role="assistant", content=message.content))
                                yield history

                            elif isinstance(message, ToolMessage):
                                tool_msg = f"🔧 调用工具: {message.name}\n{message.content}"
                                history.append(ChatMessage(role="assistant", content=tool_msg,
                                                           metadata={"title": f"🛠️ Used tool {message.name}"}))
                                yield history

            current_state = graph.get_state(config)
            if current_state.next:
                touch(thread_id)
                mw_emit(
                    "human_interrupt",
                    tenant_id=tenant_id,
                    result="interrupt",
                    request_id=req_id,
                )
                output = ("由于系统自我评估后，发现AI的回复不是非常准确，您是否 认可以下输出？\n "
                          "如果认可，请输入“approve”，否则请输入“rejected”，系统将会重新生成回复！")
                history.append(ChatMessage(role="assistant", content=output))
                yield history
            else:
                mess = current_state.values.get('messages', [])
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
                    if (
                        mw_s.mw_cache_enabled
                        and tenant_id
                        and query_text
                        and isinstance(content, str)
                        and content.strip()
                    ):
                        get_qa_cache().set(
                            str(tenant_id), str(user_id), "text", query_text, content
                        )
                    touch(thread_id)
                mw_emit("qa_end", tenant_id=tenant_id, result="ok", request_id=req_id)
        except SessionExpiredError as e:
            history.append({"role": "assistant", "content": e.user_message})
            yield history
        except ResumeConflictError as e:
            history.append({"role": "assistant", "content": e.user_message})
            yield history
        except CheckpointerFatalError as e:
            history.append({"role": "assistant", "content": e.user_message})
            yield history
        except (DependencyExhaustedError, DependencyTimeoutError):
            history.append({"role": "assistant", "content": DEP_UNAVAILABLE_USER_MESSAGE})
            yield history
    finally:
        end_qa_trace(tracer)
        reset_request_context(ctx_tokens)
        ticket.release()


css = '''
#bgc {background-color: #7FFFD4}
.feedback textarea {font-size: 24px !important}
.message { font-family: monospace; }
'''
with gr.Blocks(title='多模态RAG项目', theme=gr.themes.Soft(), css=css) as instance:
    gr.Label('老肖的多模态RAG项目', container=False)

    chatbot = gr.Chatbot(type='messages', height=450, label='AI助手',
                         bubble_full_width=False,
                         render_markdown=True,  # 启用Markdown渲染
                         line_breaks=False  # 禁用自动换行符
                         )  # 聊天记录组件

    # 多模态输入框
    chat_input = gr.MultimodalTextbox(
        file_types=['png'],
        file_count='multiple',
        placeholder='请输入文字或者图片信息...',
        show_label=False,
        sources=['upload'],
    )

    chat_input.submit(
        add_message,
        [chatbot, chat_input],
        [chatbot, chat_input]
    ).then(
        submit_llm,
        [chatbot],
        [chatbot],
    ).then(  # 回复完成后重新激活输入框
        lambda: gr.MultimodalTextbox(interactive=True),  # 匿名函数重置输入框
        None,  # 无输入
        [chat_input]  # 输出到输入框
    )

if __name__ == '__main__':
    # 启动Gradio的应用
    instance.launch(debug=True)
