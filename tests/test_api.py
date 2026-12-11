import pytest
from fastapi.testclient import TestClient

from docintel.api import app as app_module
from docintel.config import Settings


@pytest.fixture()
def client(settings: Settings):
    settings.sample_dir.mkdir(parents=True, exist_ok=True)
    (settings.sample_dir / "规范.md").write_text(
        "# 单证审核\n\n## 复核\n\n初审与复核两级留痕，导出超过 1000 条需二次审批。\n",
        encoding="utf-8",
    )
    app_module.STATE.clear()
    app_module._wire(settings)
    with TestClient(app_module.app) as c:
        yield c
    app_module.STATE.clear()


def test_health_before_ingest(client: TestClient):
    body = client.get("/health").json()
    assert body["status"] == "empty"
    assert body["chunks"] == 0


def test_ingest_then_ask(client: TestClient):
    report = client.post("/ingest", json={"clear": True}).json()
    assert report["docs"] == 1

    health = client.get("/health").json()
    assert health["status"] == "ok"

    answer = client.post("/ask", json={"question": "导出多少条需要二次审批"}).json()
    assert answer["verdict"] in {"pass", "needs_human"}
    assert answer["citations"]
    assert "1000" in answer["answer"] or "二次审批" in answer["answer"]


def test_tools_manifest(client: TestClient):
    names = [t["name"] for t in client.get("/tools").json()["tools"]]
    assert names == ["retrieve", "stats", "lookup"]


def test_ask_on_empty_index_returns_no_answer(settings: Settings):
    app_module.STATE.clear()
    app_module._wire(settings)
    with TestClient(app_module.app) as c:
        body = c.post("/ask", json={"question": "任意问题"}).json()
        assert body["verdict"] == "no_answer"
    app_module.STATE.clear()


def test_ask_validates_short_question(client: TestClient):
    resp = client.post("/ask", json={"question": "a"})
    assert resp.status_code == 422
