"""The documents that the chat answers from. Only for admins, see admin.py.

  GET    /api/admin/documents             -> {"documents": [{"id", "name", "source_type",
                                             "source_url", "status", "error", "passages",
                                             "created_at"}]}, newest first
  POST   /api/admin/documents/file?name=  the body is the file itself: a PDF or a UTF-8 text
  POST   /api/admin/documents/url         {"url"}: a web page, a PDF or a text file
  DELETE /api/admin/documents/{id}        -> 204, also deletes its passages

Both POST addresses answer {"id", "name", "is_new"} as soon as the text is read. The AI part follows
in the background: the status goes from "processing" to "ready" or "failed". `is_new` is false if
we already have the same text.

Errors: {"detail": {"code"}}
  422 "bad_document"           with a "message" for the admin
  503 "daily_limit" or "busy"  the same budget as for the chat, with "retry_after_s"
  404 "document_not_found"
"""

from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import case, delete, func, literal, select

from app.db.models import Chunk, Document
from app.ingest.extract import MAX_BYTES, DocumentError, clean_text, file_to_text, pdf_to_text
from app.ingest.fetch import url_to_text
from app.ingest.save import SaveJob, is_stuck, run_save, start_save
from app.limits import LimitError, finish, reserve_upload

router = APIRouter(prefix="/documents")

MAX_NAME_LENGTH = 200


class WebAddress(BaseModel):
    url: Annotated[str, Field(min_length=1, max_length=2000)]


@router.get("")
def list_documents(request: Request) -> dict[str, Any]:
    passages = select(func.count()).where(Chunk.document_id == Document.id).scalar_subquery()
    # The server can stop in the middle of a save. Nobody would ever change that status.
    stuck = is_stuck()
    query = select(
        Document.id,
        Document.name,
        Document.source_type,
        Document.source_url,
        case((stuck, literal("failed")), else_=Document.status).label("status"),
        case((stuck, literal("The server stopped. Add it again.")), else_=Document.error).label(
            "error"
        ),
        passages.label("passages"),
        Document.created_at,
    ).order_by(Document.created_at.desc(), Document.id.desc())
    with request.app.state.session_factory() as session:
        return {"documents": [dict(row) for row in session.execute(query).mappings()]}


@router.post("/file", status_code=status.HTTP_202_ACCEPTED)
async def add_file(
    request: Request, background: BackgroundTasks, name: Annotated[str, Query()]
) -> dict[str, Any]:
    # We read the body ourselves. FastAPI would read all of it before it checks the login.
    data = bytearray()
    async for part in request.stream():
        data += part
        if len(data) > MAX_BYTES:
            raise _bad_document(f"The file is larger than {MAX_BYTES // 1024 // 1024} MB.")

    def read() -> dict[str, Any]:
        content = bytes(data)
        is_pdf = b"%PDF-" in content[:1024]
        return {
            "text": pdf_to_text(content) if is_pdf else file_to_text(content),
            "name": name,
            "source_type": "pdf" if is_pdf else "text",
        }

    return await run_in_threadpool(_add, request, background, read)


@router.post("/url", status_code=status.HTTP_202_ACCEPTED)
def add_url(body: WebAddress, request: Request, background: BackgroundTasks) -> dict[str, Any]:
    def read() -> dict[str, Any]:
        page = url_to_text(body.url)
        return {
            "text": page.text,
            "name": page.title,
            "source_type": "url",
            "source_url": body.url.strip(),
            "page_key": page.page_key,
        }

    return _add(request, background, read)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: Annotated[int, Field(le=2**31 - 1)], request: Request) -> Response:
    with request.app.state.session_factory.begin() as session:
        command = delete(Document).where(Document.id == document_id).returning(Document.id)
        if session.scalar(command) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, {"code": "document_not_found"})
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _add(request: Request, background: BackgroundTasks, read) -> dict[str, Any]:
    """Reads the text and starts the save. The slow AI part runs after the answer."""
    state = request.app.state
    request_id = request.state.request_id
    try:
        values = read()
        values["name"] = " ".join(clean_text(values["name"]).split())[:MAX_NAME_LENGTH]
        with state.session_factory.begin() as session:
            reserve_upload(session, state.settings, request_id)
    except DocumentError as error:
        raise _bad_document(str(error)) from None
    except LimitError as error:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            {"code": error.code, "retry_after_s": error.retry_after_s},
        ) from None

    job = None
    try:
        document, job = start_save(state.session_factory, **values)
    except DocumentError as error:
        raise _bad_document(str(error)) from None
    finally:
        if job is None:  # Nothing to do for the AI: give the money back.
            finish(state.session_factory, request_id)
    if job:
        background.add_task(_run, state, job, request_id)
    return {"id": document.id, "name": document.name, "is_new": job is not None}


def _run(state, job: SaveJob, request_id: str) -> None:
    try:
        run_save(state.session_factory, state.ai, job, request_id=request_id)
    finally:
        finish(state.session_factory, request_id)


def _bad_document(message: str) -> HTTPException:
    return HTTPException(
        status.HTTP_422_UNPROCESSABLE_CONTENT, {"code": "bad_document", "message": message}
    )
