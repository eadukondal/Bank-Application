from app.policy_rag import retrieve_policy


def test_returns_citations_with_full_refs():
    res = retrieve_policy("unauthorized card payment unrecognized device")
    assert not res.abstained
    assert res.citations
    top = res.citations[0]
    assert top.document_id and top.version and top.section and top.chunk_id
    assert top.excerpt


def test_unauthorized_query_ranks_uat_policy_first():
    res = retrieve_policy("unauthorized card_online transaction device unknown")
    assert res.citations[0].document_id == "POL-UAT"


def test_abstains_on_empty_query():
    res = retrieve_policy("")
    assert res.abstained
    assert res.abstain_reason


def test_abstains_on_unrelated_query():
    res = retrieve_policy("xyzzy quux frobnicate")
    assert res.abstained
    assert res.abstain_reason
