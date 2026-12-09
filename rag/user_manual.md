# LOAN APPLICATION MANAGEMENT SYSTEM — USER MANUAL

**Version 1.0 | Last Updated: June 2026**

---

#### SECTION 1: SYSTEM OVERVIEW

The Loan Application Management System (LAMS) is a digital platform that enables applicants to submit, track, and manage their loan applications entirely online. The system supports three types of loans: personal loans, home loans, and auto loans. The platform is accessible 24/7 from any web browser.

**Key Features:**
- Online loan application submission
- Real-time status tracking
- Document upload and verification tracking
- Loan officer review dashboard
- Branch manager analytics dashboard
- Automated status notifications

---

#### SECTION 2: USER ROLES AND PERMISSIONS

The system has three user roles:

**Applicant:** Can submit applications, upload documents, and track their own application status. Cannot view other applicants' data.

**Loan Officer:** Can view all applications, update application statuses, add review remarks, and verify documents. Cannot approve disbursements (requires manager role).

**Branch Manager:** Has full access including approval of disbursements, access to the analytics dashboard, and the ability to override status transitions in exceptional cases.

---

#### SECTION 3: LOAN APPLICATION WORKFLOW

The loan application follows this step-by-step workflow:

**Step 1 — Registration:** The applicant registers on the platform with their email, phone, and basic personal information.

**Step 2 — Application Submission:** The applicant fills in the loan application form with loan type, amount requested, tenure (in months), and purpose. The application is created with status `submitted`.

**Step 3 — Document Upload:** The applicant uploads metadata for supporting documents (id_proof, income_proof, bank_statement, and for home loans: property_docs; for employed applicants: employment_letter).

**Step 4 — Loan Officer Review:** A loan officer picks up the application and changes the status to `under_review`. They may request additional documents via remarks.

**Step 5 — Decision:** The loan officer either approves or rejects the application. If approved, status changes to `approved`. If rejected, the rejection reason is recorded in remarks.

**Step 6 — Disbursement:** For approved applications, the branch manager initiates disbursement, changing status to `disbursed`. The applicant is notified.

---

#### SECTION 4: DOCUMENT REQUIREMENTS

**Personal Loan:**
- ID Proof (Aadhaar/PAN/Passport) — mandatory
- Income Proof (last 3 months salary slips) — mandatory
- Bank Statement (last 6 months) — mandatory

**Home Loan:**
- ID Proof — mandatory
- Income Proof — mandatory
- Bank Statement — mandatory
- Property Documents (sale deed, NOC, building plan approval) — mandatory
- Employment Letter (for salaried applicants) — mandatory

**Auto Loan:**
- ID Proof — mandatory
- Income Proof — mandatory
- Bank Statement — mandatory
- Vehicle quotation or proforma invoice — mandatory

---

#### SECTION 5: LOAN ELIGIBILITY CRITERIA

**Personal Loan:**
- Age: 21–60 years
- Minimum annual income: ₹2,40,000 (₹20,000/month)
- Minimum CIBIL score: 650
- Employment: Salaried or self-employed
- Maximum loan amount: ₹25,00,000
- Tenure: 12–60 months

**Home Loan:**
- Age: 21–70 years (loan must be repaid before age 70)
- Minimum annual income: ₹4,80,000 (₹40,000/month)
- Minimum CIBIL score: 700
- EMI should not exceed 50% of monthly income
- Maximum LTV: 80% of property value
- Tenure: 12–360 months (up to 30 years)

**Auto Loan:**
- Age: 21–65 years
- Minimum annual income: ₹1,80,000 (₹15,000/month)
- Minimum CIBIL score: 600
- Maximum loan amount: 90% of vehicle value
- Tenure: 12–84 months

---

#### SECTION 6: STATUS TRANSITION RULES

Applications move through statuses in a defined sequence:

- **submitted → under_review:** Loan officer picks up the application for review
- **under_review → approved:** Loan officer approves after document verification
- **under_review → rejected:** Loan officer rejects with mandatory rejection reason
- **approved → disbursed:** Branch manager initiates fund disbursement
- **No backward transitions:** Once rejected, an application cannot be reopened (a new application must be submitted)

---

#### SECTION 7: EMI CALCULATION

EMI (Equated Monthly Installment) is calculated using the formula:

```
EMI = P × r × (1+r)^n / ((1+r)^n - 1)
```

Where:
- P = Principal loan amount
- r = Monthly interest rate (annual rate ÷ 12 ÷ 100)
- n = Number of monthly installments (tenure in months)

**Example:** ₹5,00,000 loan at 12% per annum for 36 months:
- r = 12/12/100 = 0.01
- EMI = 500000 × 0.01 × (1.01)^36 / ((1.01)^36 - 1) = ₹16,607/month

---

#### SECTION 8: USING THE DASHBOARD

The dashboard provides a real-time overview of all applications:

**Summary Statistics:**
- Total applications (all statuses)
- Applications by status (submitted, under_review, approved, rejected, disbursed)
- Applications by loan type (personal, home, auto)
- Total loan amount requested

**Accessing the Dashboard:**
1. Log in with Branch Manager credentials
2. Click "Dashboard" in the navigation menu
3. Statistics refresh every 5 minutes (or manually via the refresh button)

---

#### SECTION 9: PROCESSING TIME GUIDELINES

| Loan Type | Target Processing Time | Maximum Allowed Time |
|-----------|----------------------|---------------------|
| Personal Loan | 2–3 business days | 7 business days |
| Home Loan | 7–10 business days | 21 business days |
| Auto Loan | 1–2 business days | 5 business days |

Processing time is measured from application submission to final decision (approved/rejected).

---

#### SECTION 10: SECURITY AND PRIVACY

**Authentication:** All users must log in with email and password. Sessions expire after 24 hours of inactivity.

**Data Privacy:** Applicant financial data is encrypted at rest. Bank statements and salary slips are stored securely. Only authorized personnel can access applicant data.

**Audit Trail:** Every status change is recorded in the audit log with the user who made the change, timestamp, and remarks.

---

#### SECTION 11: FREQUENTLY ASKED QUESTIONS (FAQ)

**Q: How do I check the status of my loan application?**
A: Log in to the portal, go to "My Applications," and your current status is shown next to each application. Status updates in real time when a loan officer makes changes.

**Q: What is the minimum credit score required for a personal loan?**
A: The minimum CIBIL score for a personal loan is 650. For home loans, the minimum is 700. For auto loans, the minimum is 600.

**Q: How long does the loan approval process take?**
A: Personal loans are typically processed in 2–3 business days. Home loans take 7–10 business days. Auto loans take 1–2 business days.

**Q: What documents are required for a home loan?**
A: For a home loan you need: (1) ID Proof (Aadhaar/PAN/Passport), (2) Income Proof (last 3 months salary slips or IT returns for self-employed), (3) Bank Statement (last 6 months), (4) Property Documents (sale deed, NOC, building plan approval), (5) Employment Letter (for salaried applicants).

**Q: Can I apply for a loan without a CIBIL score?**
A: Applicants without a CIBIL score (e.g., first-time borrowers) may be considered for secured loans only (home or auto loans with collateral). Personal loans require a minimum CIBIL score.

**Q: What happens if my loan application is rejected?**
A: If rejected, you will receive the rejection reason via email and in the portal. You may submit a new application after 90 days. Common rejection reasons include: insufficient income, low CIBIL score, incomplete documents, or property valuation issues.

**Q: Can I modify my application after submission?**
A: Applications cannot be modified after submission. If you made an error, contact your loan officer to withdraw the application and submit a new one.

**Q: What is the maximum loan amount for a personal loan?**
A: The maximum personal loan amount is ₹25,00,000 (25 lakhs). The actual amount approved depends on your income, credit score, and existing debt obligations.

**Q: How is my EMI calculated?**
A: EMI is calculated using the standard formula: P × r × (1+r)^n / ((1+r)^n - 1), where P is the principal, r is the monthly interest rate, and n is the tenure in months. An EMI calculator is available on the dashboard.

**Q: Can I repay my loan early?**
A: Yes, pre-payment is allowed after a minimum lock-in period of 6 months for personal loans and 12 months for home loans. Pre-payment charges of 2% on outstanding principal may apply.

**Q: What is the difference between sanction amount and disbursement amount?**
A: The sanction amount is the loan amount approved by the bank. The disbursement amount is the actual funds transferred to your account, which may differ if processing fees or insurance premiums are deducted upfront.

**Q: I uploaded a wrong document — how do I replace it?**
A: Contact your loan officer via the portal's comment section. They can mark the incorrect document and you can upload the correct one. Only unverified documents can be replaced.

**Q: What is the interest rate?**
A: Interest rates vary by loan type, tenure, and applicant profile. Current indicative rates: Personal Loans: 10.99–18% p.a., Home Loans: 8.5–12% p.a., Auto Loans: 9–14% p.a. Final rates are communicated in the sanction letter.

**Q: Is there a processing fee?**
A: Yes, a processing fee of 0.5–2% of the loan amount applies, subject to a minimum of ₹500. This is deducted from the disbursed amount.

**Q: How do I contact my loan officer?**
A: Once your application is under review, your assigned loan officer's contact details are visible in the application detail page. You can also add comments to your application which the officer will see.

**Q: My application has been under review for more than 7 days — what should I do?**
A: Contact your branch's helpdesk if your application exceeds the target processing time. Personal loans should be resolved within 7 business days, home loans within 21 business days.

**Q: Can a co-applicant be added after submission?**
A: Co-applicant details must be included at the time of submission. Adding a co-applicant after submission requires withdrawing and resubmitting the application.

**Q: What is LTV (Loan-to-Value)?**
A: LTV is the loan amount as a percentage of the property's market value for home loans. Our maximum LTV is 80%, meaning if your property is valued at ₹50 lakhs, the maximum loan amount is ₹40 lakhs.

**Q: What employment types are eligible?**
A: Both salaried and self-employed individuals are eligible. Salaried applicants must have minimum 6 months employment with the current employer. Self-employed must have a business vintage of at least 2 years.

**Q: Are there any age restrictions?**
A: Personal loans: 21–60 years. Home loans: 21–70 years (loan must be fully repaid before age 70). Auto loans: 21–65 years.

**Q: How is my annual income verified?**
A: For salaried employees, income is verified via salary slips and Form 16. For self-employed, income is verified via ITR (Income Tax Returns) for the last 2 years.

---

#### SECTION 12: TROUBLESHOOTING

**Problem: Cannot log in**
Solution: Check that Caps Lock is off. Passwords are case-sensitive. If forgotten, use the "Forgot Password" link on the login page.

**Problem: Document upload fails**
Solution: Documents must be in PDF, JPG, or PNG format. Maximum file size is 5MB per document. Ensure your internet connection is stable.

**Problem: Application stuck in "submitted" status for more than 24 hours**
Solution: This is normal — loan officers review applications during business hours (Monday–Saturday, 9 AM – 6 PM). If status doesn't change after 2 business days, contact the helpdesk.

**Problem: EMI calculator shows different amount than expected**
Solution: Verify that the interest rate entered matches the rate quoted by your loan officer. Rates may differ from indicative rates based on your profile.

---

#### SECTION 13: GLOSSARY

| Term | Definition |
|------|-----------|
| CIBIL Score | Credit score from TransUnion CIBIL ranging 300–900; higher is better |
| EMI | Equated Monthly Installment — fixed monthly payment |
| LTV | Loan-to-Value ratio — loan as % of collateral value |
| KYC | Know Your Customer — identity verification process |
| Sanction Letter | Official loan approval document from the bank |
| Disbursement | Transfer of loan funds to the borrower |
| Collateral | Asset pledged as loan security |
| NPA | Non-Performing Asset — loan with overdue payments |
| FOIR | Fixed Obligation to Income Ratio — monthly obligations ÷ income |
| Pre-EMI | Interest-only payment before full loan disbursement |
