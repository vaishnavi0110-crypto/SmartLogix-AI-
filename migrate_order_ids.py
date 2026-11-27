
import sqlite3
from datetime import datetime

DB_PATH = "smartlogix.db"

def migrate():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = OFF")

    try:
        cursor = conn.cursor()

        orders = cursor.execute("""
            SELECT id, order_id, booking_date
            FROM shipping_orders
            ORDER BY id
        """).fetchall()

        print("Total orders:", len(orders))

        for order_pk, old_id, booking_date in orders:
            if not booking_date:
                raise ValueError(
                    f"Missing booking date for order {order_pk}"
                )

            date_value = datetime.fromisoformat(
                str(booking_date)
            )

            new_id = (
                f"SLX-{date_value.strftime('%Y%m%d')}-"
                f"{order_pk:04d}"
            )

            # Update child tables first
            for table in (
                "invoices",
                "import_documents",
                "proof_of_deliveries",
            ):
                cursor.execute(
                    f"UPDATE {table} SET order_id = ? "
                    "WHERE order_id = ?",
                    (new_id, old_id)
                )

            # Update main order
            cursor.execute("""
                UPDATE shipping_orders
                SET order_id = ?
                WHERE id = ?
            """, (new_id, order_pk))

            print(old_id, "->", new_id)

        # Verify all foreign keys
        violations = cursor.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if violations:
            raise RuntimeError(
                f"Foreign key violations: {violations}"
            )

        conn.commit()
        print("\nMigration successful!")

    except Exception:
        conn.rollback()
        print("\nMigration failed. Changes rolled back.")
        raise

    finally:
        conn.close()


if __name__ == "__main__":
    migrate()
