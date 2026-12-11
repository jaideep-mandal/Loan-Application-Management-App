"""Load demo applicants and applications so the dashboard is ready for a showcase.

    python scripts/seed_demo.py

Runs the real API in-process (no server needed) against the configured database, so every
record gets proper validation, status history and audit logging. Safe to re-run: it does
nothing if the demo data already exists.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

OFFICER = {"name": "Priya Sharma", "email": "priya.sharma@loandesk.com", "password": "Demo@1234"}

# (name, email, phone, income, employment, credit, loan, amount, tenure, purpose, docs, path)
DEMO = [
    ("Asha Rao", "asha.rao@example.com", "9876500001", 1800000, "salaried", 782, "home", 4500000, 240,
     "Purchase of 2BHK apartment", ["id_proof", "income_proof", "property_docs"], ["under_review", "approved", "disbursed"]),
    ("Rahul Mehta", "rahul.mehta@example.com", "9876500002", 2400000, "salaried", 801, "home", 7500000, 300,
     "Construction of independent house", ["id_proof", "income_proof", "property_docs"], ["under_review", "approved"]),
    ("Sneha Kulkarni", "sneha.k@example.com", "9876500003", 950000, "salaried", 735, "personal", 300000, 36,
     "Wedding expenses", ["id_proof", "income_proof"], ["under_review", "approved", "disbursed"]),
    ("Vikram Singh", "vikram.singh@example.com", "9876500004", 1200000, "self_employed", 690, "auto", 900000, 60,
     "New sedan purchase", ["id_proof", "bank_statement"], ["under_review", "approved"]),
    ("Meera Iyer", "meera.iyer@example.com", "9876500005", 1500000, "self_employed", 810, "auto", 1400000, 72,
     "Family SUV", ["id_proof", "income_proof", "bank_statement"], ["under_review", "approved", "disbursed"]),
    ("Karan Shah", "karan.shah@example.com", "9876500006", 400000, "unemployed", 540, "personal", 250000, 24,
     "Debt consolidation", ["id_proof"], ["under_review", "rejected"]),
    ("Divya Nair", "divya.nair@example.com", "9876500007", 780000, "salaried", 702, "personal", 200000, 24,
     "Medical expenses", ["id_proof", "income_proof"], ["under_review"]),
    ("Arjun Reddy", "arjun.reddy@example.com", "9876500008", 3200000, "self_employed", 765, "home", 12000000, 240,
     "Commercial-cum-residential property", ["id_proof", "bank_statement"], ["under_review"]),
    ("Pooja Desai", "pooja.desai@example.com", "9876500009", 880000, "salaried", 718, "auto", 650000, 48,
     "Hatchback for daily commute", ["id_proof", "employment_letter"], ["under_review"]),
    ("Sanjay Gupta", "sanjay.gupta@example.com", "9876500010", 600000, "self_employed", 610, "personal", 450000, 36,
     "Shop renovation", ["id_proof", "bank_statement"], ["under_review", "rejected"]),
    ("Ananya Bose", "ananya.bose@example.com", "9876500011", 1100000, "salaried", 748, "personal", 500000, 48,
     "Higher education fee", ["id_proof", "income_proof"], []),
    ("Imran Khan", "imran.khan@example.com", "9876500012", 1350000, "salaried", 772, "home", 5500000, 240,
     "Ready-to-move flat", ["id_proof"], []),
    ("Lakshmi Pillai", "lakshmi.pillai@example.com", "9876500013", 720000, "salaried", 690, "auto", 500000, 36,
     "Two-wheeler upgrade to car", [], []),
    ("Nikhil Joshi", "nikhil.joshi@example.com", "9876500014", 2100000, "self_employed", 795, "personal", 1200000, 60,
     "Business working capital", ["id_proof", "income_proof", "bank_statement"], ["under_review"]),
]

REMARKS = {
    "under_review": "Documents received, assessment started",
    "approved": "Meets income and credit criteria",
    "rejected": "Credit score / income below policy threshold",
    "disbursed": "Funds released to applicant account",
}


def main() -> int:
    with TestClient(app) as client:
        api = "/api/v1"
        client.post(f"{api}/auth/register", json=OFFICER)  # 4xx when the officer already exists
        login = client.post(f"{api}/auth/login", json={"email": OFFICER["email"], "password": OFFICER["password"]})
        if login.status_code != 200:
            print(f"Could not sign in as demo officer: {login.text}")
            return 1
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        created = 0
        for (name, email, phone, income, emp, score, loan, amount, tenure, purpose, docs, path) in DEMO:
            applicant = client.post(f"{api}/applicants", headers=headers, json={
                "name": name, "email": email, "phone": phone, "annual_income": income,
                "employment_status": emp, "credit_score": score,
            })
            if applicant.status_code != 201:
                print(f"Skipping {name}: {applicant.json().get('detail', applicant.status_code)}")
                continue
            app_resp = client.post(f"{api}/applications", headers=headers, json={
                "applicant_id": applicant.json()["id"], "loan_type": loan,
                "amount_requested": amount, "tenure_months": tenure, "purpose": purpose,
            })
            app_resp.raise_for_status()
            app_id = app_resp.json()["id"]
            for doc in docs:
                client.post(f"{api}/applications/{app_id}/documents", headers=headers,
                            json={"doc_type": doc, "file_name": f"{doc}_{app_id}.pdf"}).raise_for_status()
            for new_status in path:
                client.patch(f"{api}/applications/{app_id}/status", headers=headers,
                             json={"new_status": new_status, "remarks": REMARKS[new_status]}).raise_for_status()
            created += 1

        if created == 0:
            print("Demo data already present - nothing to do.")
        else:
            print(f"Created {created} demo applications.")
        print(f"Demo login: {OFFICER['email']} / {OFFICER['password']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
