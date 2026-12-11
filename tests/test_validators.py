from docintel.etl.validators import has_blocking, validate
from docintel.models import RawDoc


def _doc(text: str, sha1: str = "x") -> RawDoc:
    return RawDoc(source="a.md", text=text, ext=".md", sha1=sha1)


def test_duplicate_is_blocking():
    issues = validate(_doc("正常内容" * 50), seen_sha1={"x"})
    assert has_blocking(issues)
    assert [i.rule for i in issues] == ["duplicate"]


def test_short_doc_only_warns():
    issues = validate(_doc("太短"), seen_sha1=set())
    assert [i.rule for i in issues] == ["too_short"]
    assert not has_blocking(issues)


def test_empty_text_is_blocking():
    issues = validate(_doc("   "), seen_sha1=set())
    assert issues[0].rule == "empty_text"
    assert has_blocking(issues)


def test_mojibake_warns():
    issues = validate(_doc("正常内容" * 50 + "锟斤拷"), seen_sha1=set())
    assert "mojibake" in [i.rule for i in issues]
    assert not has_blocking(issues)
