"""Start over with a clean dashboard (run on the AGENT Sprite).

    python3 -m scripts.reset            # asks you to type RESET
    python3 -m scripts.reset --yes

Moves the old database to gather.db.bak-<time> (nothing is deleted), removes
saved photos, and marks every email and Telegram message already received as
handled, so Uncle Gus doesn't answer old test messages.
Uncle Gus's long-term memory in Pinecone is kept (that's the "remembers you
from last time" feature). Then restart: sprite-env services restart gather
"""
import shutil
import sys
import time

from gather import store
from gather.photos import PHOTO_DIR


def main() -> None:
    if "--yes" not in sys.argv:
        if "RESET" not in input("This clears all events, guests and activity. Type RESET to continue: ").upper():
            print("Nothing changed.")
            return
    if store.DB_FILE.exists():
        backup = store.DB_FILE.with_name(f"gather.db.bak-{int(time.time())}")
        store.DB_FILE.rename(backup)
        print(f"Old data saved as {backup.name}")
    for extra in ("-wal", "-shm", "-journal"):
        p = store.DB_FILE.with_name(store.DB_FILE.name + extra)
        if p.exists():
            p.unlink()
    if PHOTO_DIR.exists():
        shutil.rmtree(PHOTO_DIR)
        print("Removed saved photos")
    store.init()
    from scripts.setup_event import baseline
    baseline()
    store.activity("info", "Fresh start")
    print("Done. Now run: sprite-env services restart gather")


if __name__ == "__main__":
    main()
