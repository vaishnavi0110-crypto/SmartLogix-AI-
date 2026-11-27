
from getpass import getpass

from backend.app.database import SessionLocal
from backend.app.models.user import UserAccount
from backend.app.security import hash_password


db = SessionLocal()

try:
    admin = db.query(UserAccount).filter(
        UserAccount.username == "Smart.admin",
        UserAccount.role == "admin"
    ).first()

    if not admin:
        print("Admin account not found.")
    else:
        new_password = getpass("Enter NEW admin password: ")
        confirm_password = getpass("Confirm NEW admin password: ")

        if len(new_password) < 12:
            print("Password must contain at least 12 characters.")

        elif new_password != confirm_password:
            print("Passwords do not match.")

        else:
            admin.hashed_password = hash_password(new_password)
            db.commit()
            print("Admin password changed successfully!")

except Exception as error:
    db.rollback()
    print("Error:", error)

finally:
    db.close()


