import os
from typing import List, Literal

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse
from opensearchpy import OpenSearch, helpers

OPENSEARCH_HOST = os.getenv("OPENSEARCH_HOST", "localhost")
OPENSEARCH_PORT = int(os.getenv("OPENSEARCH_PORT", "9200"))
INDEX_NAME = os.getenv("INDEX_NAME", "docs")

ContentType = Literal["article", "blog", "news", "doc"]

client = OpenSearch(
    hosts=[{"host": OPENSEARCH_HOST, "port": OPENSEARCH_PORT}],
    http_compress=True,
    use_ssl=False,
    verify_certs=False,
)

app = FastAPI(title="OpenSearch test: keyword search + type filter")

HTML_PAGE = """
<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Поиск по документам</title>
  <style>
    body {{ font-family: system-ui, -apple-system, Segoe UI, Roboto, Ubuntu, 'Helvetica Neue', Arial, sans-serif; margin: 24px; }}
    .container {{ max-width: 860px; margin: 0 auto; }}
    form {{ display: grid; grid-template-columns: 1fr; gap: 12px; margin-bottom: 16px; }}
    .row {{ display: flex; gap: 16px; align-items: center; flex-wrap: wrap; }}
    fieldset {{ border: 1px solid #ddd; border-radius: 8px; padding: 8px 12px; }}
    legend {{ padding: 0 6px; color: #666; }}
    input[type=text] {{ padding: 10px; border: 1px solid #ccc; border-radius: 8px; width: 100%; }}
    button {{ padding: 10px 14px; border: 0; border-radius: 8px; background: #111827; color: white; cursor: pointer; }}
    .card {{ border: 1px solid #eee; border-radius: 10px; padding: 12px 14px; margin: 10px 0; }}
    .muted {{ color: #6b7280; font-size: 12px; }}
    .title {{ font-weight: 600; margin: 0 0 4px; }}
    .hint {{ color: #6b7280; font-size: 13px; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>Поиск по документам</h1>
    <form method="get" action="/search">
      <input type="text" name="q" value="{q}" placeholder="Ключевое слово..." required />
      <fieldset>
        <legend>content_type</legend>
        {radio_buttons}
      </fieldset>
      <div class="row">
        <button type="submit">Искать</button>
        <span class="hint">Ищем в title и content. Сниппет — первые 50 символов content.</span>
      </div>
    </form>

    {results}
  </div>
</body>
</html>
"""

RADIOS = [
    ("article", "article"),
    ("blog", "blog"),
    ("news", "news"),
    ("doc", "doc"),
]

def _radio_html(active: str) -> str:
    items = []
    for value, label in RADIOS:
        checked = "checked" if value == active else ""
        items.append(
            f"<label style='margin-right:12px'><input type='radio' name='content_type' value='{value}' {checked}/> {label}</label>"
        )
    return "\n".join(items)


def ensure_index_and_seed():
    mapping = {
        "settings": {"index": {"number_of_shards": 1, "number_of_replicas": 0}},
        "mappings": {
            "properties": {
                "title": {"type": "text"},
                "content": {"type": "text"},
                "content_type": {"type": "keyword"},
            }
        },
    }

    if not client.indices.exists(INDEX_NAME):
        client.indices.create(index=INDEX_NAME, body=mapping)

    count = client.count(index=INDEX_NAME)["count"]
    if count == 0:
        docs = [
            {"title": "FastAPI quickstart", "content": "Build APIs with Python using FastAPI and uvicorn.", "content_type": "article"},
            {"title": "OpenSearch intro", "content": "OpenSearch is a community-driven search and analytics suite.", "content_type": "doc"},
            {"title": "Blog: async tasks", "content": "We used Celery and Redis to run background jobs.", "content_type": "blog"},
            {"title": "News: release 2.13", "content": "OpenSearch 2.13 ships performance and stability improvements.", "content_type": "news"},
            {"title": "Blog: indexing tips", "content": "Use bulk API and proper analyzers for speed.", "content_type": "blog"},
        ]
        actions = [{"_op_type": "index", "_index": INDEX_NAME, "_source": d} for d in docs]
        helpers.bulk(client, actions)


@app.on_event("startup")
def _startup():
    ensure_index_and_seed()


def keyword_search(q: str, content_type: ContentType) -> List[dict]:
    """Ищем по ключевому слову в title и content + фильтр по content_type.
    Возвращаем список словарей: {title, snippet} (первые 50 символов content).
    """
    query = {
        "bool": {
            "must": {
                "multi_match": {
                    "query": q,
                    "fields": ["title^2", "content"],
                    "operator": "and",
                }
            },
            "filter": {"term": {"content_type": content_type}},
        }
    }

    resp = client.search(index=INDEX_NAME, body={"query": query, "size": 20})
    results = []
    for hit in resp.get("hits", {}).get("hits", []):
        src = hit.get("_source", {})
        content = (src.get("content") or "")[:50]
        results.append({"title": src.get("title"), "snippet": content})
    return results


@app.get("/", response_class=HTMLResponse)
async def home():
    q = "fastapi"
    ct: ContentType = "article"
    results = keyword_search(q, ct)
    cards = "\n".join(
        f"<div class='card'><div class='title'>{r['title']}</div><div class='muted'>{r['snippet']}</div></div>"
        for r in results
    ) or "<p class='muted'>Нет результатов</p>"

    html = HTML_PAGE.format(q=q, radio_buttons=_radio_html(ct), results=cards)
    return HTMLResponse(html)


@app.get("/search", response_class=HTMLResponse)
async def search(q: str = Query(..., min_length=1), content_type: ContentType = Query("article")):
    results = keyword_search(q, content_type)
    cards = "\n".join(
        f"<div class='card'><div class='title'>{r['title']}</div><div class='muted'>{r['snippet']}</div></div>"
        for r in results
    ) or "<p class='muted'>Нет результатов</p>"

    html = HTML_PAGE.format(q=q, radio_buttons=_radio_html(content_type), results=cards)
    return HTMLResponse(html)


@app.get("/health")
async def health():
    try:
        return {"opensearch": bool(client.ping()), "index": INDEX_NAME}
    except Exception as e:
        return {"opensearch": False, "error": str(e)}
