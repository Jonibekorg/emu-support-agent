"""Is the key for the evaluation right? It sends no question to the AI, so it costs nothing.

  python eval/check_key.py                        the live website
  python eval/check_key.py http://127.0.0.1:8010  our own computer

It needs only Python, nothing else must be installed. The key is typed hidden, so it is not saved
in the command history.
"""

import json
import sys
import uuid
from getpass import getpass
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

LIVE = "https://emu-support-api.onrender.com"


def check(api: str, key: str) -> str:
    # This conversation does not exist. With the right key the server looks for it and answers 404,
    # before it saves anything or asks the AI.
    body = {"message": "key check", "conversation_id": str(uuid.uuid4())}
    headers = {"Content-Type": "application/json", "X-Eval-Key": key, "User-Agent": "emu-eval"}
    request = Request(f"{api}/api/chat", json.dumps(body).encode(), headers)
    try:
        # The free server sleeps without visitors and needs about a minute to wake up.
        with urlopen(request, timeout=120) as response:
            return f"Unexpected answer: {response.status}"
    except HTTPError as error:
        if error.code == 404 and b"Conversation not found" in error.read():
            return "The key is right."
        if error.code == 401:
            return "The key is wrong, or EVAL_KEY is not set on the server."
        if error.code in (429, 503):
            return f"A limit is reached or the server is busy ({error.code}). Try again later."
        return f"Unexpected answer: {error.code}"
    except (URLError, TimeoutError) as error:
        return f"No connection: {error}"


def main() -> None:
    api = (sys.argv[1] if len(sys.argv) > 1 else LIVE).rstrip("/")
    address = urlsplit(api)
    if address.scheme != "https" and address.hostname not in ("127.0.0.1", "localhost"):
        sys.exit("The address must start with https://, or everybody on the way can read the key.")
    key = getpass("Evaluation key (hidden): ").strip()
    if not key.isascii() or not key.isprintable():
        sys.exit("The key has a strange character. Copy it again.")
    result = check(api, key)
    print(result)
    sys.exit(result != "The key is right.")


if __name__ == "__main__":
    main()
