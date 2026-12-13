
from sqlalchemy import inspect

from database.database import engine, Base
# Register all tables before create_all, including authentication and import history.
from database import auth_models, models


def main():

    # Ensure we are using PostgreSQL
    if engine.dialect.name != "postgresql":
        raise RuntimeError(
            "Expected PostgreSQL. Check database/database.py."
        )

    # Get registered database tables
    expected = set(Base.metadata.tables)

    if not expected:
        raise RuntimeError("No table definitions registered.")

    # Connect and create missing tables
    with engine.begin() as conn:

        database = conn.exec_driver_sql(
            "SELECT current_database()"
        ).scalar_one()

        Base.metadata.create_all(bind=conn)

        # Verify created tables
        existing = set(inspect(conn).get_table_names())

        missing = expected - existing

        if missing:
            raise RuntimeError(
                "Missing tables: " + ", ".join(sorted(missing))
            )

    # Display results
    print(f"Connected database: {database}")
    print(f"Schema tables verified: {len(expected)}")

    for name in sorted(expected):
        print(f"  OK: {name}")

    print(
        "\nSchema initialized successfully. "
        "No source data imported."
    )


if __name__ == "__main__":
    main()
