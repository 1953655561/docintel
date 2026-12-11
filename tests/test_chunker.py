from docintel.etl.chunker import chunk_document, split_sections


SAMPLE = """# 标题一

第一段内容，讲的是报关单证的必备要素与填报要求，需要完整且可核验。

第二段内容，讲的是复核流程与留痕要求，初审和复核都要记录。

# 标题二

第三段内容，讲的是时效要求与超时登记的处理方式。
"""


def test_split_sections_keeps_titles():
    sections = split_sections(SAMPLE)
    titles = [t for t, _ in sections]
    assert "标题一" in titles and "标题二" in titles


def test_chunk_respects_size_and_keeps_section():
    chunks = chunk_document(SAMPLE, doc_id=1, source="a.md", size=60, overlap=10)
    assert chunks
    assert all(len(c.text) <= 60 + 20 for c in chunks)  # 允许 overlap 带来的少量超出
    assert {c.section for c in chunks} == {"标题一", "标题二"}


def test_chunk_seq_is_continuous():
    chunks = chunk_document(SAMPLE, doc_id=1, source="a.md", size=80, overlap=20)
    assert [c.seq for c in chunks] == list(range(len(chunks)))


def test_long_paragraph_is_hard_split():
    body = "很长的一段" * 200
    chunks = chunk_document(body, doc_id=1, source="b.txt", size=100, overlap=0)
    assert len(chunks) > 1
    assert all(len(c.text) <= 100 for c in chunks)
