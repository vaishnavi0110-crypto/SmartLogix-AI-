
import sqlite3

DB_PATH = "smartlogix.db"

connection = sqlite3.connect(DB_PATH)
cursor = connection.cursor()

cursor.execute("PRAGMA table_info(shipping_rates)")
columns = [column[1] for column in cursor.fetchall()]

if "service_type" not in columns:
    cursor.execute("""
        ALTER TABLE shipping_rates
        ADD COLUMN service_type VARCHAR DEFAULT 'Air'
    """)
    print("SUCCESS: service_type column added.")
else:
    print("INFO: service_type column already exists.")

connection.commit()
connection.close()

print("Database migration completed.")
