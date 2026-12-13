import argparse
import re

from getpass import getpass

from sqlalchemy import select, insert
from sqlalchemy.exc import IntegrityError

from database.database import engine

from database.auth_models import (
    metadata,
    users,
    auth_sessions,
)

from services.auth_service import hash_password


def main():

    parser = argparse.ArgumentParser(
        description="Create an application user."
    )

    parser.add_argument(
        "--username",
        required=True,
    )

    parser.add_argument(
        "--role",
        choices=["admin", "viewer"],
        required=True,
    )

    args = parser.parse_args()

    username = args.username.strip().lower()

    if not re.fullmatch(
        r"[a-z0-9_.-]{3,100}",
        username,
    ):

        print(
            "Username must contain 3 to 100 "
            "valid characters."
        )

        return

    print(
        "Target database host:",
        engine.url.host,
    )

    print("Username:", username)
    print("Role:", args.role)

    confirmation = input(
        "Create user in this database? (yes/no): "
    ).strip().lower()

    if confirmation != "yes":

        print("Operation cancelled.")
        return

    password = getpass("Enter password: ")

    if not 12 <= len(password) <= 128:

        print(
            "Password must contain "
            "12 to 128 characters."
        )

        return

    confirm_password = getpass(
        "Confirm password: "
    )

    if password != confirm_password:

        print("Passwords do not match.")
        return

    # Create only the two authentication tables.
    metadata.create_all(
        bind=engine,
        tables=[
            users,
            auth_sessions,
        ],
    )

    with engine.connect() as conn:

        existing_user = conn.execute(
            select(users.c.user_id).where(
                users.c.username == username
            )
        ).scalar_one_or_none()

    if existing_user is not None:

        print("This username already exists.")
        return

    encrypted_password = hash_password(
        password
    )

    try:

        with engine.begin() as conn:

            conn.execute(
                insert(users).values(
                    username=username,
                    password_hash=encrypted_password,
                    role=args.role,
                    is_active=True,
                )
            )

    except IntegrityError:

        print("User creation failed.")
        return

    print()
    print("Authentication tables are ready.")
    print("User created successfully.")
    print("Username:", username)
    print("Role:", args.role)


if __name__ == "__main__":

    main()