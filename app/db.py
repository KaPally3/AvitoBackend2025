import os
import time
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base, Session
from sqlalchemy.exc import OperationalError

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg2://postgres:postgres@db:5432/postgres",
)

engine = create_engine(DATABASE_URL, future=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    db: Session = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init_db_with_retry(retries: int = 10, delay_seconds: int = 2) -> None:
    """
    Wait PostgreSQL.
    """
    from . import models

    for i in range(retries):
        try:
            Base.metadata.create_all(bind=engine)
            return
        except OperationalError:
            if i == retries - 1:
                raise
            time.sleep(delay_seconds)
