import os
import tempfile
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import bundle, graph, jobs
from . import evidence as e
from .store import Vault


@asynccontextmanager
async def lifetime(app):
    event = threading.Event()
    with Vault() as v:
        app.state.worker = threading.Thread(
            target=jobs.worker, args=(v.root, event), daemon=True
        )
    app.state.worker.start()
    try:
        yield
    finally:
        event.set()
        app.state.worker.join(timeout=12)


api = FastAPI(docs_url=None, redoc_url=None, lifespan=lifetime)
prefix = "/api/v1"
PORT = int(os.environ.get("FOLIO_PORT", "18765"))
if not 1024 <= PORT <= 65535:
    raise ValueError("Invalid studio port")


@api.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    return JSONResponse(
        {
            "code": "INVALID_REQUEST",
            "message": "Check request fields and limits.",
            "request_id": e.uid(),
        },
        422,
    )


async def local(request: Request, call_next):
    host = request.headers.get("host")
    origin = request.headers.get("origin")
    if (
        host not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")
        or origin
        and origin != "http://" + host
        or request.headers.get("sec-fetch-site", "none") not in ("same-origin", "none")
    ):
        return Response(status_code=403)
    if request.method != "GET":
        if request.headers.get("x-foliograph") != "studio":
            return Response(status_code=403)
        limit = (
            1024**3
            if request.url.path.endswith(("/import-proof", "/bundles/import"))
            else e.LIMIT
        )
        if (
            not request.headers.get("content-length", "").isdigit()
            or int(request.headers["content-length"]) > limit + 65536
            or "transfer-encoding" in request.headers
        ):
            return Response(status_code=413)
    try:
        response = await call_next(request)
    except (FileExistsError, KeyError, BufferError) as exc:
        code = (
            409
            if isinstance(exc, FileExistsError)
            else 404
            if isinstance(exc, KeyError)
            else 503
        )
        return JSONResponse(
            {
                "code": str(code),
                "message": {
                    409: "Conflicting request or version",
                    404: "Unknown record",
                    503: "Queue full",
                }[code],
                "request_id": e.uid(),
            },
            code,
        )
    except Exception:  # noqa: BLE001 - redact all exception details at HTTP boundary
        return JSONResponse(
            {
                "code": "INVALID_EVIDENCE",
                "message": "Could not process this file or evidence. Check format, limits and integrity.",
                "request_id": e.uid(),
            },
            422,
        )
    return response


@api.middleware("http")
async def secure_response(request: Request, call_next):
    response = await local(request, call_next)
    response.headers.update(
        {
            "Referrer-Policy": "no-referrer",
            "Cross-Origin-Resource-Policy": "same-origin",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'",
        }
    )
    return response


@api.get(prefix + "/health")
def health():
    from .credentials import readiness

    with Vault() as v:
        integrity = v.db.execute("pragma quick_check").fetchone()[0]
    return {
        "signer": "locked",
        "worker": "running" if api.state.worker.is_alive() else "offline",
        "c2pa": readiness(),
        "database": integrity,
    }


@api.get(prefix + "/library")
def library(
    before: Annotated[int | None, Query(ge=1, le=2**63 - 1)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 48,
):
    with Vault() as v:
        return {**v.page(before, limit), "policy": v.policy(False)}


@api.post(prefix + "/projects", status_code=201)
def new_project(name: Annotated[str, Form()]):
    with Vault() as v:
        return {"id": v.project(name), "name": name}


@api.get(prefix + "/projects")
def projects():
    with Vault() as v:
        names = {row["project"] for row in v.items() if "project" in row}
        registered = dict(v.db.execute("select name,id from projects"))
        return [
            {"id": registered.get(name), "name": name}
            for name in sorted(names | set(registered))
        ]


@api.post(prefix + "/assets/import", status_code=201)
def capture(
    file: UploadFile,
    idempotency_key: Annotated[str | None, Header()] = None,
    parent: Annotated[list[str] | None, Form()] = None,
    project: str = Form("Studio"),
):
    with Vault(isolate=True) as v:
        return v.add(
            file.file,
            Path(file.filename or "asset").name,
            parent or (),
            project,
            request_key=idempotency_key,
        )


@api.get(prefix + "/preview/{version}")
def preview(version: str):
    with Vault(isolate=True) as v:
        p = v.preview(version)
    if isinstance(p, bytes):
        return Response(p, media_type="image/png")
    return JSONResponse(p)


@api.get(prefix + "/versions/{version}/components")
def snapshot(version: str):
    with Vault() as v:
        return v.snapshot(version)


@api.post(prefix + "/versions/{version}/credentials")
def credential_report(version: str):
    from .credentials import FORMATS
    from .media_worker import run

    with Vault() as vault:
        o = vault.get(version)[0]["outputs"][0]
        if Path(o["name"]).suffix.lower().lstrip(".") not in FORMATS:
            return {"external": "UNSUPPORTED"}
        result = run(vault.path("blobs", o["blob_digest"]), o["name"], "credentials")
        if result["blob_digest"] != o["blob_digest"]:
            raise ValueError("Changed asset")
        return result


@api.get(prefix + "/manifest/{version}")
def manifest(version: str):
    with Vault() as v:
        p, h = v.get(version)
        return Response(
            v.read("claims", h) if h else e.canonical(p), media_type="application/json"
        )


@api.post(prefix + "/verify/{version}")
def verify(version: str):
    with Vault() as v:
        return v.report(version)


@api.post(prefix + "/compare/{a}/{b}")
def compare(a: str, b: str):
    from .similarity import compare_versions

    with Vault(isolate=True) as v:
        return compare_versions(v, a, b, overlay=True)


@api.get(prefix + "/versions/{version}/candidates")
def candidates(version: str, k: Annotated[int, Query(ge=1, le=50)] = 5):
    from .similarity import nearest

    with Vault(isolate=True) as v:
        return nearest(v, version, k)


@api.post(prefix + "/trust/{decision}/{key}")
def decide(
    decision: str, key: str, authorization: Annotated[str | None, Header()] = None
):
    from .permissions import consume

    with Vault() as v:
        if not consume(v, decision, key, authorization):
            raise HTTPException(403, "Terminal authorization required")
        v.decide(key, decision)
    return {"decision": decision}


@api.post(prefix + "/import-proof")
@api.post(prefix + "/bundles/import")
def review(
    file: UploadFile, expected: str = Form(""), commit_digest: str | None = Form(None)
):
    with Vault() as v:
        return bundle.review(v, file.file, expected, commit_digest)


@api.get(prefix + "/versions/{version}/lineage")
def lineage(version: str):
    with Vault() as v:
        return graph.lineage(v, version)


@api.get(prefix + "/assets/{asset}/versions")
def versions(
    asset: str, after: int = 0, limit: Annotated[int, Query(ge=1, le=100)] = 30
):
    with Vault() as v:
        rows = [
            row
            for row in v.items()
            if row.get("outputs") and row["outputs"][0]["asset_id"] == asset
        ]
        return {
            "items": rows[after : after + limit],
            "next": after + limit if len(rows) > after + limit else None,
        }


@api.post(prefix + "/verify", status_code=202)
def enqueue(
    version: Annotated[str, Form()],
    idempotency_key: Annotated[str, Header()],
    expected: str = Form(""),
):
    with Vault() as v:
        _, root = v.get(version)
        if not root:
            raise HTTPException(409, "Unsigned version")
        return {
            "id": jobs.submit(
                v,
                idempotency_key,
                "verify",
                {"root": root, "version": version, "expected": expected},
            )
        }


@api.post(prefix + "/benchmark", status_code=202)
def benchmark(idempotency_key: Annotated[str, Header()]):
    with Vault() as v:
        return {"id": jobs.submit(v, idempotency_key, "benchmark", {})}


@api.get(prefix + "/jobs")
def recent():
    with Vault() as v:
        return [
            dict(
                zip(
                    ["id", "kind", "created", "state", "progress", "attempts"],
                    row,
                    strict=True,
                )
            )
            for row in v.db.execute(
                "select id,kind,created,state,progress,attempts from jobs order by rowid desc limit 32"
            )
        ]


@api.get(prefix + "/jobs/{job}")
@api.get(prefix + "/verifications/{job}")
def job_status(job: str):
    with Vault() as v:
        return jobs.lookup(v, job)


@api.post(prefix + "/jobs/{job}/cancel")
def cancel(job: str):
    with Vault() as v:
        return jobs.cancel(v, job)


@api.get(prefix + "/export/{version}")
def export(
    version: str, proof: bool = False, omit: Annotated[list[str] | None, Query()] = None
):
    f = tempfile.TemporaryFile()  # noqa: SIM115 - ownership passes to streaming iterator
    try:
        with Vault() as v:
            bundle.export(v, version, f, proof, omit or ())
    except (OSError, ValueError, KeyError, RuntimeError):
        f.close()
        raise HTTPException(409, "Incomplete evidence")
    f.seek(0)

    def chunks():
        with f:
            while block := f.read(1024**2):
                yield block

    return StreamingResponse(
        chunks(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{version}.zip"'},
    )


dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if not dist.exists():
    dist = Path(__file__).resolve().parent / "static"
if dist.exists():
    api.mount("/", StaticFiles(directory=dist, html=True))
