
import requests
import csv
from getpass import getpass

BASE_URL = "http://127.0.0.1:8002"

QUESTIONS = [
    "How many invoices are there in total?",
    "What is the total invoice amount?",
    "How many invoices are paid?",
    "How many invoices are unpaid?",
    "How many invoices are pending?",
    "How many partially paid invoices are there?",
    "What is the total outstanding amount?",
    "What is the total amount received from customers?",
    "Show me the invoice status summary.",
    "Which invoices are overdue?",
    "Which customers have pending invoice payments?",
    "What is the highest invoice amount?",
    "What is the lowest invoice amount?",
    "What is the average invoice amount?",
    "How many payment transactions are recorded?",
    "Show me the payment status summary.",
    "Which invoices have been fully paid?",
    "How many payments are still pending?",
    "How many shipments are currently in transit?",
    "Give me the total shipment revenue and shipment status summary."
]

def main():
    print("=" * 60)
    print("       SMARTLOGIX AI - ACCOUNTS AI AGENT TEST")
    print("=" * 60)

    username = input("Accounts Username: ").strip()
    password = getpass("Accounts Password: ")

    login = requests.post(
        f"{BASE_URL}/api/auth/login",
        json={"username": username, "password": password},
        timeout=30
    )

    if login.status_code != 200:
        print("LOGIN FAILED:", login.status_code, login.text)
        return

    login_data = login.json()
    token = login_data.get("access_token")
    role = login_data.get("role")

    if not token:
        print("ERROR: Access token missing.")
        return

    print("\nLogin successful!")
    print("Username:", login_data.get("username"))
    print("Role:", role)

    if str(role).lower() != "accounts":
        print("WARNING: Logged-in user role is not accounts.")
        print("Stopping test to avoid testing with the wrong role.")
        return

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }

    results = []
    received = 0
    failed = 0

    for number, question in enumerate(QUESTIONS, start=1):
        print("\n" + "=" * 60)
        print(f"QUESTION {number}/20: {question}")

        try:
            response = requests.post(
                f"{BASE_URL}/api/support/chat",
                headers=headers,
                json={"message": question},
                timeout=90
            )

            if response.status_code == 200:
                data = response.json()
                answer = (
                    data.get("answer")
                    or data.get("response")
                    or data.get("reply")
                    or str(data)
                )
                status = "RECEIVED"
                received += 1
                print("STATUS: RECEIVED")
                print("AI ANSWER:", answer)

            else:
                status = f"HTTP ERROR {response.status_code}"
                answer = response.text
                failed += 1
                print("STATUS:", status)
                print("ERROR:", answer)

        except requests.exceptions.RequestException as error:
            status = "CONNECTION ERROR"
            answer = str(error)
            failed += 1
            print("ERROR:", answer)

        results.append({
            "Question No": number,
            "Question": question,
            "Status": status,
            "Answer": answer
        })

    with open(
        "accounts_ai_test_report.csv",
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["Question No", "Question", "Status", "Answer"]
        )
        writer.writeheader()
        writer.writerows(results)

    print("\n" + "=" * 60)
    print("          ACCOUNTS AI TEST SUMMARY")
    print("=" * 60)
    print("Total Questions :", len(QUESTIONS))
    print("Answers Received:", received)
    print("Failed Requests :", failed)
    print("Report Saved    : accounts_ai_test_report.csv")
    print("=" * 60)
    print("Note: HTTP 200 confirms API response, not answer accuracy.")

if __name__ == "__main__":
    main()
