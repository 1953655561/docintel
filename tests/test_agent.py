from docintel.agent.reviewer import review
from docintel.llm.mock import MockLLM
from docintel.llm.prompts import build_messages
from docintel.models import Chunk
from docintel.agent.orchestrator import Orchestrator
from docintel.rag.index import HybridIndex

CONTEXTS = [
    "装箱单件数需与提运单一致，不一致时以提运单为准。",
    "批量导出超过 1000 条需二次审批。",
]


def test_missing_citation_needs_human():
    result = review("装箱单以提运单为准。", CONTEXTS)
    assert result.verdict == "needs_human"
    assert not result.ok


def test_out_of_range_citation_is_rejected():
    result = review("装箱单以提运单为准[9]。", CONTEXTS)
    assert result.verdict == "reject"


def test_hallucinated_number_needs_human():
    result = review("导出超过 5000 条需要三次审批[2]。", CONTEXTS)
    assert result.verdict == "needs_human"
    assert "数字" in result.reasons[0]


def test_grounded_answer_passes():
    result = review("装箱单与提运单不一致时以提运单为准[1]。", CONTEXTS)
    assert result.verdict == "pass"
    assert result.ok


def test_no_answer_is_recognised():
    result = review("根据现有资料无法回答该问题。", CONTEXTS)
    assert result.verdict == "no_answer"
    assert result.ok


def test_mock_llm_answers_with_citation():
    messages = build_messages("多少条导出需要二次审批", [(("a.md"), "节1", CONTEXTS[1])])
    result = MockLLM().complete(messages, contexts=[CONTEXTS[1]], question="多少条导出需要二次审批")
    assert "[1]" in result.text
    assert "1000" in result.text


def test_orchestrator_end_to_end():
    chunks = [Chunk(doc_id=1, seq=i, text=t, section="节", source="a.md") for i, t in enumerate(CONTEXTS)]
    index = HybridIndex().build(chunks)
    answer = Orchestrator(index, MockLLM(), top_k=2).ask("导出多少条要二次审批")
    assert answer.verdict == "pass"
    assert answer.citations
    assert answer.latency_ms >= 0
    assert any("retrieve" in step for step in answer.trace)


def test_orchestrator_without_hits_returns_no_answer():
    index = HybridIndex().build([])
    answer = Orchestrator(index, MockLLM()).ask("任意问题")
    assert answer.verdict == "no_answer"
