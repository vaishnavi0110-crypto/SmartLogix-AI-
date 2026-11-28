
import requests
import csv
import getpass
from datetime import datetime

BASE_URL = "http://127.0.0.1:8002"

print("=" * 65)
print("       SMARTLOGIX OPERATIONS AI - 20 QUESTIONS TEST")
print("=" * 65)

username = input("Operations Username: ")
password = getpass.getpass("Operations Password: ")

login_response = requests.post(
    f"{BASE_URL}/api/auth/login",
    json={
        "username": username,
        "password": password
    },
    timeout=30
)

if login_response.status_code != 200:
    print("OPERATIONS LOGIN FAILED:", login_response.text)
    raise SystemExit

token = login_response.json().get("access_token")

if not token:
    print("Login succeeded but access token was not returned.")
    raise SystemExit

print("\nOPERATIONS LOGIN SUCCESS")

headers = {
    "Authorization": f"Bearer {token}"
}

questions = [
    "How many shipments are currently in transit?",
    "Show all delayed shipments with their shipment IDs and customer names.",
    "Show the shipment status summary.",
    "How many shipments have been delivered?",
    "How many shipments are currently dispatched?",
    "Show all overdue shipments with expected delivery dates.",
    "Show the latest shipment booking.",
    "Which are the most common shipping routes?",
    "How many total shipment bookings are there?",
    "Show the shipment details for SLX-20261110-0002.",
    "Which shipments are awaiting delivery?",
    "Show all shipments with Booking Confirmed status.",
    "Show all shipments currently in transit with their IDs.",
    "Which shipments have been delayed?",
    "Show the available shipping services.",
    "What is the total number of unique customers?",
    "Show the latest shipment status updates.",
    "Give me an operational performance summary.",
    "Which routes have the highest shipment volume?",
    "What actions should an operations manager take for overdue shipments?"
]

results = []
received = 0
failed = 0

print("\nStarting Operations AI testing...\n")

for index, question in enumerate(questions, start=1):

    print("=" * 65)
    print(f"QUESTION {index}/20: {question}")

    try:
        response = requests.post(
            f"{BASE_URL}/api/support/chat",
            headers=headers,
            json={
                "message": question,
                "session_id": f"operations-test-{index}",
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
                received += 1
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

report_name = "operations_ai_test_report.csv"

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
print("       OPERATIONS AI TEST SUMMARY")
print("=" * 65)
print("Total Questions :", len(questions))
print("Answers Received:", received)
print("Failed Requests :", failed)
print("Report Saved    :", report_name)
print("=" * 65)
print("Note: RECEIVED means a response was returned, not that it is accurate.")
