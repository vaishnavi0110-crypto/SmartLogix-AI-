import sqlite3
from datetime import datetime

DB = "smartlogix.db"
conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row

try:
    conn.execute("BEGIN")

    # Read existing clients without deleting or changing them
    clients = conn.execute(
        "SELECT client_name, client_code FROM shipping_clients"
    ).fetchall()

    client_map = {
        row["client_name"].strip().lower(): row["client_code"]
        for row in clients
    }

    # Generate new client codes after the existing highest code
    existing_codes = [
        int(row["client_code"][3:])
        for row in clients
        if row["client_code"].startswith("SMT")
        and row["client_code"][3:].isdigit()
    ]
    next_code = max(existing_codes, default=0) + 1
    clients_created = 0

    orders = conn.execute(
        "SELECT * FROM shipping_orders ORDER BY id"
    ).fetchall()

    materials = [
        "General Cargo",
        "Electronics",
        "Documents",
        "Fragile Goods",
        "Textile",
        "Machinery",
        "Perishable Goods",
        "Other",
    ]

    zones = ["South", "West", "East", "North"]
    updated = 0

    for order in orders:
        oid = order["id"]
        customer = (order["customer_name"] or f"Legacy Customer {oid}").strip()
        key = customer.lower()

        # Reuse an exact existing client name; otherwise create a demo client
        if key not in client_map:
            code = f"SMT{next_code:03d}"
            next_code += 1

            conn.execute(
                """
                INSERT INTO shipping_clients
                (client_name, client_code, created_at)
                VALUES (?, ?, ?)
                """,
                (customer, code, datetime.now().isoformat())
            )

            client_map[key] = code
            clients_created += 1

        values = {
            "client_code": client_map[key],
            "consignee_name": f"{customer} Receiving",
            "origin_pincode": f"{900000 + oid:06d}",
            "destination_pincode": f"{910000 + oid:06d}",
            "zone": zones[(oid - 1) % 4],
            "number_of_boxes": 2 + (oid % 18),
            "actual_weight": round(15 + (oid * 2.35), 2),
            "material_type": materials[(oid - 1) % len(materials)],
        }

        # Update only missing values; preserve all existing booking details
        assignments = []
        params = []

        for column, value in values.items():
            if order[column] is None or str(order[column]).strip() == "":
                assignments.append(f"{column} = ?")
                params.append(value)

        if assignments:
            params.append(oid)
            conn.execute(
                f"UPDATE shipping_orders SET {', '.join(assignments)} WHERE id = ?",
                params
            )
            updated += 1

    conn.commit()

    print("SUCCESS: Old booking data updated.")
    print("Total bookings checked:", len(orders))
    print("Bookings with missing fields updated:", updated)
    print("New demo clients created:", clients_created)

    remaining = conn.execute("""
        SELECT COUNT(*) FROM shipping_orders
        WHERE client_code IS NULL OR consignee_name IS NULL
           OR origin_pincode IS NULL OR destination_pincode IS NULL
           OR zone IS NULL OR number_of_boxes IS NULL
           OR actual_weight IS NULL OR material_type IS NULL
    """).fetchone()[0]

    print("Bookings still missing required fields:", remaining)

except Exception:
    conn.rollback()
    raise

finally:
    conn.close()
