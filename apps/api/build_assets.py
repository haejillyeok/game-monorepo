"""Rust 서버에서 사용하는 읽기 전용 명사 색인과 API 문서를 만든다."""
import json
import sys
from pathlib import Path

from fastapi.openapi.docs import (
    get_redoc_html,
    get_swagger_ui_html,
    get_swagger_ui_oauth2_redirect_html,
)

from domains.word_chain.noun_index import build_index
from main import app, asyncapi


def build_assets(directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    index = directory / "nouns.sqlite3"
    temp = directory / "nouns.tmp"
    temp.unlink(missing_ok=True)
    build_index(temp)
    temp.replace(index)

    for name, spec in (("openapi", app.openapi()), ("asyncapi", asyncapi())):
        (directory / f"{name}.json").write_text(json.dumps(spec, ensure_ascii=False))
    swagger = get_swagger_ui_html(
        openapi_url=app.openapi_url, title="해질녘 API",
        oauth2_redirect_url=app.swagger_ui_oauth2_redirect_url,
    )
    redoc = get_redoc_html(openapi_url=app.openapi_url, title="해질녘 API")
    (directory / "docs.html").write_bytes(swagger.body)
    (directory / "redoc.html").write_bytes(redoc.body)
    (directory / "redirect.html").write_bytes(get_swagger_ui_oauth2_redirect_html().body)


if __name__ == "__main__":
    build_assets(Path(sys.argv[1] if len(sys.argv) > 1 else "assets"))
