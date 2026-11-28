
import requests
import csv
import getpass
from datetime import datetime

BASE_URL = "http://127.0.0.1:8002"

print("=" * 65)
print("          SMARTLOGIX CRM AI - 20 QUESTIONS TEST")
print("=" * 65)

# CRM Login
username = input("CRM Username: ")
password = getpass.getpass("CRM Password: ")

login_response = requests.post(
    f"{BASE_URL}/api/auth/login",
    json={
        "username": username,
        "password": password
    },
    timeout=30
)

if login_response.status_code != 200:
    print("CRM LOGIN FAILED:", login_response.text)
    raise SystemExit

token = login_response.json().get("access_token")

if not token:
    print("Login succeeded but access token was not returned.")
    raise SystemExit

print("\nCRM LOGIN SUCCESS")

headers = {
    "Authorization": f"Bearer {token}"
}

# CRM AI Questions
questions = [
    "How many unique customers are registered in SMARTLOGIX?",
    "Show the total number of shipments.",
    "How many shipments are currently in transit?",
    "How many shipments have been delivered?",
    "How many shipments are delayed?",
    "Show the total shipment revenue.",
    "Which are the most common shipping routes?",
    "Show the list of customers.",
    "How many bookings were created?",
    "Show the latest shipment booking.",
    "Which customer has the highest number of bookings?",
    "Show the shipment status summary.",
    "How many customers have repeat bookings?",
    "Show the available shipping services.",
    "What are the details of a customer's shipment?",
    "How can a CRM manager follow up with customers?",
    "Show the latest customer booking details.",
    "How many invoices are generated?",
    "Which customers have pending payments?",
    "Give me a CRM performance summary."
]

results = []
passed = 0
failed = 0

print("\nStarting CRM AI testing...\n")

for index, question in enumerate(questions, start=1):

    print("=" * 65)
    print(f"QUESTION {index}/20: {question}")

    try:
        response = requests.post(
            f"{BASE_URL}/api/support/chat",
            headers=headers,
            json={
                "message": question,
                "session_id": f"crm-test-{index}",
                "stream": False
            },
            timeout=90
        )

        answer = ""
        status = "FAILED"

        if response.status_code == 200:
            data = response.json()
            answer = data.get("reply", "")

            if answer and answer.strip():
                status = "RECEIVED"
                passed += 1
            else:
                answer = "Empty AI response"
                failed += 1
        else:
            answer = response.text
            failed += 1

        print("STATUS:", status)
        print("AI ANSWER:", answer)

        results.append({
            "Question_No": index,
            "Question": question,
            "HTTP_Status": response.status_code,
            "Test_Status": status,
            "AI_Answer": answer,
            "Tested_At": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        })

    except requests.RequestException as error:
        failed += 1
        print("STATUS: FAILED")
        print("ERROR:", str(error))

        results.append({
            "Question_No": index,
            "Question": question,
            "HTTP_Status": "ERROR",
            "Test_Status": "FAILED",
            "AI_Answer": str(error),
            "Tested_At": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        })

# Save CSV report
report_name = "crm_ai_test_report.csv"

with open(report_name, "w", newline="", encoding="utf-8-sig") as file:
    writer = csv.DictWriter(
        file,
        fieldnames=[
            "Question_No",
            "Question",
            "HTTP_Status",
            "Test_Status",
            "AI_Answer",
            "Tested_At"
        ]
    )
    writer.writeheader()
    writer.writerows(results)

print("\n" + "=" * 65)
print("             CRM AI TEST SUMMARY")
print("=" * 65)
print("Total Questions :", len(questions))
print("Answers Received:", passed)
print("Failed Requests :", failed)
print("Report Saved    :", report_name)
print("=" * 65)
print("Note: RECEIVED means an answer was returned, not that it is accurate.")
