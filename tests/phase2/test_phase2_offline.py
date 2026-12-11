"""Offline mode: saved answers + live application data, no API key or network."""
from __future__ import annotations

import pytest
from langchain_core.runnables import RunnableLambda

from app.models.applicant import Applicant, EmploymentStatus
from app.models.application import ApplicationStatus, LoanApplication, LoanType
from rag import offline, rag_chain


@pytest.fixture
def seeded(db_session):
    applicant = Applicant(
        name="Asha", email="a@x.com", phone="9999999999", credit_score=720,
        annual_income=900000, employment_status=EmploymentStatus.salaried,
    )
    db_session.add(applicant)
    db_session.flush()
    for loan_type, amount, status in [
        (LoanType.home, 2_000_000, ApplicationStatus.approved),
        (LoanType.personal, 300_000, ApplicationStatus.submitted),
        (LoanType.auto, 500_000, ApplicationStatus.rejected),
    ]:
        db_session.add(
            LoanApplication(applicant_id=applicant.id, loan_type=loan_type,
                            amount_requested=amount, tenure_months=24, purpose="x", status=status)
        )
    db_session.commit()
    return db_session


@pytest.mark.parametrize(
    "question,expected",
    [
        ("What documents are required for a home loan?", "Property Documents"),
        ("What is the minimum credit score for a loan?", "650"),
        ("How is my EMI calculated?", "16,607"),
        ("What happens if my application is rejected?", "90 days"),
        ("Is there a processing fee?", "₹500"),
    ],
)
def test_saved_answers(seeded, question, expected):
    result = offline.answer_offline(question, db=seeded)
    assert result["mode"] == "offline"
    assert expected in result["answer"]


def test_suggested_questions_all_answerable(seeded):
    for q in offline.suggested_questions():
        assert offline.answer_offline(q, db=seeded)["answer"] != offline.NO_MATCH, q


def test_live_counts_and_totals(seeded):
    assert "3 application(s)" in offline.answer_offline("How many applications are there right now?", db=seeded)["answer"]
    assert "2,800,000" in offline.answer_offline("What is the total amount requested?", db=seeded)["answer"]
    assert "1 application(s) are currently approved" in offline.answer_offline("How many applications are approved?", db=seeded)["answer"]


def test_latest_applications_listed(seeded):
    answer = offline.answer_offline("Show the latest applications", db=seeded)["answer"]
    assert "home loan" in answer and "auto loan" in answer


def test_saved_answer_includes_current_data(seeded):
    answer = offline.answer_offline("What happens if my application is rejected?", db=seeded)["answer"]
    assert "Currently 1 application(s) are rejected" in answer


def test_empty_portfolio_reports_zeros(db_session):
    answer = offline.answer_offline("How many applications are there right now?", db=db_session)["answer"]
    assert "0 application(s)" in answer


def test_unknown_and_empty_questions(seeded):
    assert offline.answer_offline("What is the capital of France?", db=seeded)["answer"] == offline.NO_MATCH
    assert offline.answer_offline("  ", db=seeded)["num_sources"] == 0


def test_documents_question_is_not_hijacked_by_live_data(seeded):
    answer = offline.answer_offline("How many documents are needed for a home loan?", db=seeded)["answer"]
    assert "Property Documents" in answer


def test_online_failure_falls_back_to_offline():
    retriever = RunnableLambda(lambda q: (_ for _ in ()).throw(ConnectionError("no internet")))
    result = rag_chain.answer_question(
        "What is the minimum credit score for a loan?", None, retriever, offline_fallback=True
    )
    assert result["mode"] == "offline" and "650" in result["answer"]


def test_failure_still_raises_by_default():
    retriever = RunnableLambda(lambda q: (_ for _ in ()).throw(ConnectionError("no internet")))
    with pytest.raises(ConnectionError):
        rag_chain.answer_question("q", None, retriever)


def test_chatbot_runs_in_offline_mode_without_key(monkeypatch):
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("GOOGLE_API_KEY", "")
    path = Path(__file__).resolve().parents[2] / "rag" / "chatbot.py"
    at = AppTest.from_file(str(path), default_timeout=30).run()
    assert not at.exception
    assert any("Offline mode" in w.value for w in at.warning)
    at.chat_input[0].set_value("What is the minimum credit score for a loan?").run()
    assert "650" in at.chat_message[-1].markdown[0].value


def test_match_questions_while_typing():
    assert offline.match_questions("docum home")[0] == "What documents are required for a home loan?"
    assert "credit score" in offline.match_questions("cibil")[0].lower()
    assert offline.match_questions("") == []
    assert offline.match_questions("xqzv") == []


def test_fallback_offers_closed_prompts():
    retriever = RunnableLambda(lambda q: (_ for _ in ()).throw(ConnectionError("down")))
    result = rag_chain.answer_question("What is the capital of France?", None, retriever, offline_fallback=True)
    assert result["mode"] == "offline"


def test_chat_offers_choices_on_no_match(monkeypatch):
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("GOOGLE_API_KEY", "")
    path = Path(__file__).resolve().parents[2] / "rag" / "chatbot.py"
    at = AppTest.from_file(str(path), default_timeout=30).run()
    at.chat_input[0].set_value("What is the capital of France?").run()
    labels = [b.label for b in at.button]
    assert any("documents" in label for label in labels if label)
    assert any(b.key and b.key.startswith("choice_") for b in at.button)
    choice = next(b for b in at.button if b.key and b.key.startswith("choice_"))
    choice.click().run()
    assert not at.exception
    assert len(at.chat_message) >= 4


def test_quick_find_selectbox_exists_and_runs_selection(monkeypatch):
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("GOOGLE_API_KEY", "")
    path = Path(__file__).resolve().parents[2] / "rag" / "chatbot.py"
    at = AppTest.from_file(str(path), default_timeout=30).run()
    box = at.selectbox(key="quick_find")
    box.select("How is my EMI calculated?").run()
    assert not at.exception
    assert "16,607" in at.chat_message[-1].markdown[-1].value
