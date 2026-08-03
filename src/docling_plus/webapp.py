"""Local-only web interface for docling-plus.

The web application keeps uploaded documents in a temporary workspace on the
same machine. It does not configure CORS or any remote storage integration.
"""
import json
import shutil
import tempfile
import threading
import webbrowser
import zipfile
from contextlib import asynccontextmanager
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Callable
from uuid import uuid4


ALLOWED_SUFFIXES = {
    ".docx", ".pdf", ".pptx", ".xlsx", ".html", ".htm",
    ".png", ".jpg", ".jpeg", ".tif", ".tiff",
}
DOWNLOADS = {
    "markdown": ("document.optimized.md", "text/markdown; charset=utf-8", ".optimized.md"),
    "native": ("document.native.md", "text/markdown; charset=utf-8", ".native.md"),
    "json": ("document.docling.json", "application/json", ".docling.json"),
    "index": ("table-index.json", "application/json", ".table-index.json"),
    "qa": ("qa-report.json", "application/json", ".qa-report.json"),
    "manifest": ("manifest.json", "application/json", ".manifest.json"),
    "package": ("package.zip", "application/zip", "-docling-plus.zip"),
}


@dataclass
class StoredJob:
    job_id: str
    root: Path
    package_dir: Path
    source_name: str
    source_bytes: int
    status: str
    metrics: dict
    gates: list[dict]


class JobRegistry:
    def __init__(self) -> None:
        self._items: dict[str, StoredJob] = {}
        self._lock = threading.Lock()

    def add(self, job: StoredJob) -> None:
        with self._lock:
            self._items[job.job_id] = job

    def get(self, job_id: str) -> StoredJob | None:
        with self._lock:
            return self._items.get(job_id)

    def remove(self, job_id: str) -> bool:
        with self._lock:
            job = self._items.pop(job_id, None)
        if job:
            shutil.rmtree(job.root, ignore_errors=True)
            return True
        return False

    def cleanup(self) -> None:
        with self._lock:
            jobs = list(self._items.values())
            self._items.clear()
        for job in jobs:
            shutil.rmtree(job.root, ignore_errors=True)


def _safe_upload_name(filename: str | None) -> str:
    name = Path(filename or "document").name.strip()
    return name or "document"


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _make_zip(package_dir: Path, destination: Path) -> None:
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(package_dir.iterdir()):
            if path.is_file() and path != destination:
                archive.write(path, arcname=path.name)


def _public_job(job: StoredJob) -> dict:
    return {
        "job_id": job.job_id,
        "status": job.status,
        "source": {"name": job.source_name, "bytes": job.source_bytes},
        "metrics": job.metrics,
        "gates": job.gates,
        "downloads": {
            key: f"/api/jobs/{job.job_id}/download/{key}" for key in DOWNLOADS
        },
    }


def create_app(
    *,
    converter: Callable | None = None,
    workspace_root: Path | str | None = None,
    max_upload_bytes: int = 200 * 1024 * 1024,
):
    from . import __version__

    try:
        from fastapi import FastAPI, File, HTTPException, UploadFile
        from fastapi.responses import FileResponse, JSONResponse
        from starlette.concurrency import run_in_threadpool
        from starlette.staticfiles import StaticFiles
    except ImportError as exc:  # pragma: no cover - exercised by CLI installation checks
        raise RuntimeError(
            "Web dependencies are missing. Install with: pip install 'docling-plus[web]'"
        ) from exc

    if converter is None:
        from .converter import convert_document

        converter = convert_document

    workspace = Path(workspace_root).expanduser().resolve() if workspace_root else None
    if workspace:
        workspace.mkdir(parents=True, exist_ok=True)
    registry = JobRegistry()

    @asynccontextmanager
    async def lifespan(_app):
        yield
        registry.cleanup()

    app = FastAPI(
        title="docling-plus local workspace",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    static_dir = files("docling_plus.web").joinpath("static")
    app.mount("/assets", StaticFiles(directory=str(static_dir)), name="assets")

    @app.get("/", include_in_schema=False)
    async def index():
        return FileResponse(static_dir.joinpath("index.html"), media_type="text/html")

    @app.get("/api/health")
    async def health():
        return {"status": "ok", "scope": "local_only", "max_upload_bytes": max_upload_bytes}

    @app.post("/api/convert")
    async def convert(file: UploadFile = File(...)):
        source_name = _safe_upload_name(file.filename)
        suffix = Path(source_name).suffix.lower()
        if suffix not in ALLOWED_SUFFIXES:
            allowed = ", ".join(sorted(ALLOWED_SUFFIXES))
            raise HTTPException(status_code=415, detail=f"不支持 {suffix or '无扩展名'}，可用格式：{allowed}")

        root = Path(tempfile.mkdtemp(prefix="docling-plus-web-", dir=workspace))
        source_dir = root / "source"
        package_dir = root / "package"
        source_dir.mkdir()
        source_path = source_dir / source_name
        source_bytes = 0
        try:
            with source_path.open("wb") as handle:
                while chunk := await file.read(1024 * 1024):
                    source_bytes += len(chunk)
                    if source_bytes > max_upload_bytes:
                        raise HTTPException(
                            status_code=413,
                            detail=f"文件超过 {max_upload_bytes // (1024 * 1024)} MB 限制",
                        )
                    handle.write(chunk)
            if source_bytes == 0:
                raise HTTPException(status_code=400, detail="文件为空")

            result = await run_in_threadpool(converter, source_path, package_dir)
            qa = _read_json(package_dir / "qa-report.json")
            _make_zip(package_dir, package_dir / "package.zip")
            job = StoredJob(
                job_id=uuid4().hex,
                root=root,
                package_dir=package_dir,
                source_name=source_name,
                source_bytes=source_bytes,
                status=result["status"],
                metrics=qa.get("metrics", {}),
                gates=qa.get("gates", []),
            )
            registry.add(job)
            return JSONResponse(_public_job(job))
        except HTTPException:
            shutil.rmtree(root, ignore_errors=True)
            raise
        except Exception as exc:
            shutil.rmtree(root, ignore_errors=True)
            raise HTTPException(status_code=500, detail=f"转换失败：{exc}") from exc
        finally:
            await file.close()

    @app.get("/api/jobs/{job_id}")
    async def get_job(job_id: str):
        job = registry.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="转换任务不存在或已清理")
        return _public_job(job)

    @app.get("/api/jobs/{job_id}/download/{kind}")
    async def download(job_id: str, kind: str):
        job = registry.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="转换任务不存在或已清理")
        if kind not in DOWNLOADS:
            raise HTTPException(status_code=404, detail="下载类型不存在")
        stored_name, media_type, download_suffix = DOWNLOADS[kind]
        path = job.package_dir / stored_name
        if not path.is_file():
            raise HTTPException(status_code=404, detail="产物尚未生成")
        stem = Path(job.source_name).stem
        return FileResponse(path, media_type=media_type, filename=f"{stem}{download_suffix}")

    @app.delete("/api/jobs/{job_id}")
    async def delete_job(job_id: str):
        if not registry.remove(job_id):
            raise HTTPException(status_code=404, detail="转换任务不存在或已清理")
        return {"status": "deleted"}

    return app


def run_web(
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
    max_upload_mb: int = 200,
) -> int:
    try:
        import uvicorn
    except ImportError as exc:
        raise RuntimeError(
            "Web dependencies are missing. Install with: pip install 'docling-plus[web]'"
        ) from exc

    app = create_app(max_upload_bytes=max_upload_mb * 1024 * 1024)
    url = f"http://{host}:{port}"
    if host not in {"127.0.0.1", "localhost", "::1"}:
        print("[docling-plus][warning] 当前监听地址可被其他设备访问，请确认网络边界。")
    if open_browser:
        timer = threading.Timer(0.8, webbrowser.open, args=(url,))
        timer.daemon = True
        timer.start()
    print(f"[docling-plus] 本地工作台：{url}")
    print("[docling-plus] 文件仅在本机临时目录处理，停止服务后清理。")
    uvicorn.run(app, host=host, port=port, log_level="info")
    return 0
