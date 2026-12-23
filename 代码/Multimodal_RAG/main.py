import os
from pathlib import Path
from typing import Any, Dict, List

import gradio as gr

from dots_ocr.parser import do_parse
from milvus_db.db_operator import do_save_to_milvus
from splitters.splitter_md import MarkdownDirSplitter
from utils.common_utils import delete_directory_if_non_empty, get_filename, get_sorted_md_files
from utils.ingest_jobs import (
    MSG_EXEC_FAILED,
    MSG_NOT_FOUND,
    IngestFaultError,
    IngestJobNotFoundError,
    IngestQueueFullError,
    get_ingest_job_manager,
)
from utils.log_utils import log
from utils.path_jail import PathJailError, assert_readable_path, get_allowed_read_roots
from utils.settings import (
    ConfigMissingError,
    get_settings,
    require_embedding_keys,
    require_milvus,
    require_paths,
    safe_error_message,
)


def _assert_md_dir_under_jail(md_dir: str) -> None:
    """Plan D17: directory must resolve under allowed read roots."""
    roots = get_allowed_read_roots()
    if not roots:
        raise PathJailError("roots_empty")
    resolved = Path(md_dir).expanduser().resolve()
    for r in roots:
        try:
            if resolved == r or resolved.is_relative_to(r):
                return
        except (ValueError, OSError):
            continue
    raise PathJailError("outside_root")


def get_ingest_job_status(job_id: str) -> dict:
    """Query ingest job status for UI/ops (Plan D16)."""
    try:
        rec = get_ingest_job_manager().get_job(job_id)
        out: dict[str, Any] = {
            "job_id": rec.job_id,
            "status": rec.status,
            "error_code": rec.error_code,
        }
        if rec.status == "failed" and rec.error_code == "exec_error":
            out["message"] = MSG_EXEC_FAILED
        elif rec.status == "failed" and rec.error_code == "timeout":
            out["message"] = MSG_EXEC_FAILED
        return out
    except IngestJobNotFoundError as e:
        return {"error": e.user_message or MSG_NOT_FOUND}


class ProcessorAPP:

    def __init__(self):
        self.pdf_path = None
        self.md_dir = None
        self.md_files = None
        self.file_contents = {}

    def upload_pdf(self, pdf_file):
        """处理PDF的文件上传"""
        log.info(f"上传pdf文件：{pdf_file}")
        self.pdf_path = pdf_file if pdf_file else None
        if self.pdf_path:
            return [
                f"PDF已上传: {os.path.basename(self.pdf_path)}",  # status
                gr.Button(interactive=True)
            ]
        else:
            return [
                "上传文件没有成功，请重新上传PDF文件",  # status
                gr.Button(interactive=False)
            ]

    def parse_pdf(self):
        """解析pdf文件，变成多个md文件"""
        try:
            settings = require_paths()
            base_md_dir = str(settings.rag_output_path)
        except ConfigMissingError as e:
            return [
                safe_error_message(e),
                gr.Dropdown(interactive=False),
                gr.Button(interactive=True),
                gr.update(interactive=False),
            ]
        md_files_dir = os.path.join(base_md_dir, get_filename(self.pdf_path, False))
        delete_directory_if_non_empty(md_files_dir)
        do_parse(input_path=self.pdf_path, num_thread=32, no_fitz_preprocess=True)
        if os.path.isdir(md_files_dir):
            self.md_dir = md_files_dir
            log.info(f"PDF已解析，生成了{len(os.listdir(md_files_dir))}个md文件")
            self.md_files = get_sorted_md_files(self.md_dir)
            log.info(f"PDF已解析，生成的MD文件列表：{self.md_files}")
            for f in self.md_files:
                try:
                    with open(f, 'r', encoding='utf-8') as file:
                        self.file_contents[f] = file.read()
                except Exception as e:
                    print(f"读取文件 {f} 时出错: {e}")
                    self.file_contents[f] = f"读取文件内容时出错: {e}"
            file_names = [os.path.basename(f) for f in self.md_files]
            return [
                f"解析完成，共 {len(self.md_files)} 个MD文件",
                gr.Dropdown(choices=file_names, label="MD文件列表", interactive=True),
                gr.Button(interactive=False),
                gr.update(interactive=True)
            ]

        else:
            return [
                f"解析失败！",
                gr.Dropdown(interactive=False),
                gr.Button(interactive=True),
                gr.update(interactive=False)
            ]

    def select_md_file(self, selected_file):
        """选择一个md文件，并展示它的内容"""
        log.info(f"选择文件：{selected_file}")
        if selected_file:
            show_file = None
            for f in self.md_files:
                if os.path.basename(f) == selected_file:
                    show_file = f
                    break
            if show_file and show_file in self.file_contents:
                return self.file_contents[show_file]
            else:
                return "没有找到该文件"
        else:
            return "文件内容加载失败,选择的文件不对"

    def save_to_knowledge(self):
        """存入知识库（提交建库作业，不阻塞等待完成）。"""
        if not self.md_dir:
            return "请先解析PDF文件"
        try:
            require_paths()
            require_embedding_keys()
            require_milvus()
            settings = get_settings()
            images_dir = str(settings.rag_images_path)
            settings.rag_images_path.mkdir(parents=True, exist_ok=True)
            settings.rag_output_path.mkdir(parents=True, exist_ok=True)
        except ConfigMissingError as e:
            return safe_error_message(e)

        try:
            _assert_md_dir_under_jail(self.md_dir)
            if self.pdf_path:
                assert_readable_path(self.pdf_path)
        except PathJailError as e:
            return e.user_message

        md_dir = self.md_dir
        pdf_path = self.pdf_path

        def _runner():
            splitter = MarkdownDirSplitter(images_output_dir=images_dir)
            result = splitter.process_md_dir(md_dir, pdf_path)
            res: List[Dict] = do_save_to_milvus(result)
            for i, doc in enumerate(res):
                print(f"\n文档 #{i + 1}:")
                print(doc["text"], doc["image_path"])
            return len(res)

        try:
            job_id = get_ingest_job_manager().submit_job(_runner)
        except IngestQueueFullError as e:
            return e.user_message
        except IngestFaultError as e:
            return e.user_message

        return f"已提交建库作业 job_id={job_id}"

    def create_interface(self):
        """创建一个构建多模态知识库的界面"""

        with gr.Blocks() as app:
            gr.Markdown("## PDF解析与知识库存储和构建")

            with gr.Row():
                pdf_upload = gr.File(label="上传PDF文件")
                parse_btn = gr.Button("解析PDF", variant="primary", interactive=False)

            status = gr.Textbox(label="状态", value="等待操作...", interactive=False)

            with gr.Row():
                file_dropdown = gr.Dropdown(choices=[], label="MD文件列表", interactive=False)
                content = gr.Textbox(label="文件内容", lines=20, interactive=False)

            save_btn = gr.Button("存入知识库", variant="secondary", interactive=False)

            pdf_upload.change(
                fn=self.upload_pdf,
                inputs=pdf_upload,
                outputs=[status, parse_btn]
            )

            parse_btn.click(
                fn=self.parse_pdf,
                inputs=[],
                outputs=[status, file_dropdown, parse_btn, save_btn]
            )

            file_dropdown.change(
                fn=self.select_md_file,
                inputs=file_dropdown,
                outputs=content
            )

            save_btn.click(
                fn=self.save_to_knowledge,
                inputs=[],
                outputs=status
            )

        return app


if __name__ == '__main__':
    try:
        require_paths()
        require_embedding_keys()
        require_milvus()
    except ConfigMissingError as e:
        print(safe_error_message(e))
        raise SystemExit(1) from e
    app = ProcessorAPP()
    interface = app.create_interface()
    interface.launch()
