"""The HTTP interface required by the homework assignment."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn

from lawlinks import LawLinkExtractor
from webui.routes import STATIC, router as ui_router


class LawLink(BaseModel):
    law_id: int | None = None
    article: str | None = None
    point_article: str | None = None
    subpoint_article: str | None = None


class LinksResponse(BaseModel):
    links: list[LawLink]


class TextRequest(BaseModel):
    text: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.extractor = LawLinkExtractor.from_path(Path(__file__).with_name("law_aliases.json"))
    yield


app = FastAPI(title="Law Links Service", version="0.1.0", lifespan=lifespan)
app.include_router(ui_router)
app.mount("/ui", StaticFiles(directory=STATIC), name="ui")


@app.post("/detect", response_model=LinksResponse)
def detect(data: TextRequest, request: Request) -> LinksResponse:
    return LinksResponse(links=request.app.state.extractor.extract(data.text))


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "healthy"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8978, access_log=False)
