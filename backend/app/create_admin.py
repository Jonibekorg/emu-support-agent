"""Creates an admin, or changes the password of an existing one.

  python -m app.create_admin           in the database from .env
  python -m app.create_admin --online  asks for the address of another database, for example Neon

The password and the address are typed hidden, so they are not saved in the command history.
"""

import sys
from getpass import getpass

from sqlalchemy import make_url
from sqlalchemy.exc import SQLAlchemyError

from app.auth import clean_email, set_admin
from app.config import Settings, get_settings
from app.db.session import make_session_factory


def main() -> None:
    if "--online" in sys.argv[1:]:
        address = getpass("Database address (hidden): ").strip().strip("'\"")
        try:
            url = Settings(_env_file=None, database_url=address).database_url
            target = make_url(url)
        except (ValueError, SQLAlchemyError):
            sys.exit("This is not a database address.")  # Without the address: it has a password.
    else:
        url = get_settings().database_url
        target = make_url(url)
    print(f"Database: {target.database} on {target.host}")

    email = clean_email(input("Admin email: "))
    if "@" not in email:
        sys.exit("This is not an email address.")
    password = getpass("New password (hidden): ")
    if getpass("The same password again: ") != password:
        sys.exit("The passwords are different. Nothing was changed.")

    try:
        with make_session_factory(url).begin() as session:
            created = set_admin(session, email, password)
    except ValueError as error:
        sys.exit(f"{error} Nothing was changed.")
    except SQLAlchemyError as error:
        sys.exit(f"The database did not accept it ({type(error).__name__}). Is it up to date?")
    print("The admin is ready." if created else "The password is changed. Old sessions are closed.")


if __name__ == "__main__":
    main()
