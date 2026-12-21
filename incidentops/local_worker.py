"""SQLite-friendly polling worker for local demo only; use Celery in the Compose stack."""
import time

from .config import Settings
from .db import Store
from .flow import investigate


def main():
    config = Settings.from_env()
    config.validate()
    store = Store(config.database_url)
    try:
        while True:
            for job in store.pending():
                try:
                    investigate(store, job)
                except Exception:
                    print(f'Investigation failed: {job}; inspect incident status and retry explicitly.')
            time.sleep(2)
    finally:
        store.engine.dispose()


if __name__ == '__main__':
    main()
