"""Creates an admin, or changes the password of an existing one.

  python -m app.create_admin           in the database from .env
  python -m app.create_admin --online  asks for the address of another database, for example Neon

The password and the address are typed hidden, so they are not saved in the command history.
"""

import sys
from getpass import getpass

from sqlalchemy import make_url
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from app.auth import clean_email, set_admin
from app.config import Settings, get_settings
from app.db.session import make_session_factory


def _online_url(address: str) -> str:
    url = make_url(Settings(_env_file=None, database_url=address).database_url)
    if (url.host or "").endswith(".neon.tech"):
        # Encrypted from the first byte. Some networks swallow the normal greeting of Postgres, and
        # then the connection waits until it times out (seen on a real Wi-Fi).
        url = url.update_query_dict({"sslmode": "require"} | dict(url.query))
        url = url.update_query_dict({"sslnegotiation": "direct"})
    return url.render_as_string(hide_password=False)


def main() -> None:
    if "--online" in sys.argv[1:]:
        address = getpass("Database address (hidden): ").strip().strip("'\"")
        try:
            url = _online_url(address)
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
    except OperationalError as error:
        # The reason of the database: a wrong host or password, for example. It never contains the
        # password itself.
        sys.exit(f"No connection to the database. Nothing was changed.\n{error.orig}")
    except SQLAlchemyError as error:
        sys.exit(f"The database did not accept it ({type(error).__name__}). Is it up to date?")
    print("The admin is ready." if created else "The password is changed. Old sessions are closed.")


if __name__ == "__main__":
    main()
