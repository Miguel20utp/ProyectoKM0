"""Base para repositorios SQLAlchemy."""

from sqlalchemy.orm import Session


class Repository:
    def __init__(self, session: Session):
        self.session = session
