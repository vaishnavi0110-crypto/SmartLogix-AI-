
import json
import urllib.request
import urllib.error
import getpass

BASE_URL = "http://127.0.0.1:8002"

QUESTIONS = [
    "How many total shipments are there?",
    "How many shipments are delayed?",
    "How many shipments have been delivered?",
    "How many shipments are currently in transit?",
    "How many shipments are cancelled?",
    "How many pending shipments are there?",
    "How many shipments were booked today?",
    "How many shipments were booked yesterday?",
    "How many shipments were booked this month?",
    "What is the total freight revenue?",
    "Show customer-wise freight revenue.",
    "Who is the top customer by revenue?",
    "Which customers have the most shipments?",
    "Show customers with multiple bookings.",
    "What is the customer retention rate?",
    "List all customer names.",
    "How many new customers registered today?",
    "What are the top five destinations?",
    "What is the busiest shipping route?",
    "How many shipments are there from Chennai to Singapore?",
    "Show the latest booking.",
    "Show the latest five bookings.",
    "Show booking details.",
    "Compare all shipment statuses.",
    "Show monthly shipment performance.",
    "Give me the operational performance summary.",
    "Which shipment has the highest freight value?",
    "What is the most frequently used shipping type?",
    "Show revenue by shipping type.",
    "Show the average freight by service type.",
    "Show total shipments by shipping type.",
    "Show shipments by service type.",
    "How many active shipping rates are available?",
    "What is the total number of shipping rates?",
    "Show the rate summary.",
    "What is the average transit time?",
    "Compare active and inactive shipping rates.",
    "How many invoices are there?",
    "What is the total invoice amount?",
    "What is the total paid amount?",
    "Show the payment summary.",
    "Show outstanding payment details.",
    "List pending invoices.",
    "List overdue invoices.",
    "Show partially paid invoices.",
    "Show invoice collection performance.",
    "Show pending E-Way Bills.",
    "Show generated E-Way Bill details.",
    "Show incomplete shipment documentation.",
    "Show staff role distribution.",
]


def post_request(endpoint, payload, token=None):
    url = BASE_URL + endpoint

    headers = {"Content-Type": "application/json"}

    if token:
        headers["Authorization"] = "Bearer " + token

    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        body = response.read().decode("utf-8")
        return response.status, json.loads(body)


def main():
    print("=" * 65)
    print("       SMARTLOGIX AI - ADMIN CHATBOT TEST")
    print("=" * 65)

    username = input("Admin username: ").strip()
    password = getpass.getpass("Admin password: ")

    print("\nLogging in...")

    try:
        status, login_data = post_request(
            "/api/auth/login",
            {
                "username": username,
                "password": password,
            },
        )
    except urllib.error.HTTPError as error:
        print("LOGIN FAILED:", error.code)
        print(error.read().decode("utf-8", errors="replace"))
        return
    except Exception as error:
        print("LOGIN ERROR:", error)
        return

    token = login_data.get("access_token")
    role = str(login_data.get("role", "")).lower()

    if not token:
        print("Login failed: access token not received.")
        return

    if role != "admin":
        print("STOP: This test requires an Admin account.")
        print("Logged-in role:", role)
        return

    print("Admin login successful!")
    print("Starting 50 questions...\n")

    api_pass = 0
    api_fail = 0
    review = 0

    for number, question in enumerate(QUESTIONS, start=1):
        print("-" * 65)
        print(f"QUESTION {number}/50: {question}")

        try:
            status, result = post_request(
                "/api/support/chat",
                {
                    "message": question,
                    "session_id": "admin-50-test",
                    "stream": False,
                },
                token,
            )

            reply = str(result.get("reply", "")).strip()
            source = result.get("source", "Not provided")

            if status == 200 and reply:
                if "I can answer authorized questions" in reply:
                    review += 1
                    print("RESULT: REVIEW - No matching answer")
                else:
                    api_pass += 1
                    print("RESULT: API PASS")
            else:
                api_fail += 1
                print("RESULT: API FAIL")

            print("SOURCE:", source)
            print("AI ANSWER:", reply[:500] if reply else "Empty response")

        except urllib.error.HTTPError as error:
            api_fail += 1
            print("RESULT: API FAIL")
            print("HTTP ERROR:", error.code)
            print(error.read().decode("utf-8", errors="replace"))

        except Exception as error:
            api_fail += 1
            print("RESULT: API FAIL")
            print("ERROR:", error)

    print("\n" + "=" * 65)
    print("             FINAL TEST SUMMARY")
    print("=" * 65)
    print("Total Questions :", len(QUESTIONS))
    print("API Pass        :", api_pass)
    print("API Fail        :", api_fail)
    print("Need Review     :", review)
    print("=" * 65)
    print("Test completed.")


if __name__ == "__main__":
    main()
