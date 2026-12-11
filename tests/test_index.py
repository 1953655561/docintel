from docintel.models import Chunk
from docintel.rag.index import HybridIndex
from docintel.rag.tokenize import tokenize


def _chunks() -> list[Chunk]:
    texts = [
        "装箱单件数需与提运单一致，不一致时以提运单为准。",
        "原产地证签发日期不得晚于装运日期，否则视为单证过期。",
        "手机号脱敏保留前三位与后四位，中间以星号替代。",
        "批量导出超过 1000 条需二次审批。",
    ]
    return [Chunk(doc_id=1, seq=i, text=t, section=f"节{i}", source="a.md") for i, t in enumerate(texts)]


def test_tokenize_mixes_ascii_and_cjk_bigrams():
    toks = tokenize("报关单 No.123")
    assert "123" in toks
    assert "报关" in toks and "关单" in toks


def test_search_ranks_relevant_chunk_first():
    index = HybridIndex().build(_chunks())
    hits = index.search("装箱单和提运单件数不一致听谁的", top_k=2)
    assert hits
    assert "提运单为准" in hits[0][0].text


def test_search_returns_scores_sorted_desc():
    index = HybridIndex().build(_chunks())
    scores = [s for _, s in index.search("脱敏 手机号", top_k=4)]
    assert scores == sorted(scores, reverse=True)


def test_empty_query_returns_empty():
    index = HybridIndex().build(_chunks())
    assert index.search("   ", top_k=3) == []


def test_vectors_are_exportable_and_reloadable():
    index = HybridIndex().build(_chunks())
    vectors = index.export_vectors()
    assert len(vectors) == len(index.chunks)
    reloaded = HybridIndex().build(index.chunks, vectors)
    assert reloaded.search("单证过期", top_k=1)[0][0].text == index.search("单证过期", top_k=1)[0][0].text
