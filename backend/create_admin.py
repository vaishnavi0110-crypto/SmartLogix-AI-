
from getpass import getpass

from backend.app.database import Base, engine, SessionLocal
from backend.app.models.user import UserAccount
from backend.app.security import hash_password


def create_admin():
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()

    try:
        existing = db.query(UserAccount).filter(
            UserAccount.role == "admin"
        ).first()

        if existing:
            print("Admin account already exists.")
            return

        username = input("Enter Admin username: ").strip()
        full_name = input("Enter Admin full name: ").strip()
        email = input("Enter Admin email: ").strip() or None

        if len(username) < 3 or len(full_name) < 2:
            print("Username or full name is too short.")
            return

        password = input("Enter Admin password (minimum 12 characters): ")
        confirm = getpass("Confirm Admin password: ")

        if len(password) < 12:
            print("Password must contain at least 12 characters.")
            return

        if password != confirm:
            print("Passwords do not match.")
            return

        admin = UserAccount(
            username=username,
            full_name=full_name,
            email=email,
            hashed_password=hash_password(password),
            role="admin",
            is_active=True,
            must_change_password=False,
        )

        db.add(admin)
        db.commit()

        print("Admin account created successfully!")
        print("Username:", username)
        print("Role: admin")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    create_admin()
