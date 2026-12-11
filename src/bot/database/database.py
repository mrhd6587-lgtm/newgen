"""
إدارة قاعدة البيانات لبوت تيليجرام تيكنو
"""
import logging
from typing import Optional, Any, Dict
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import SQLAlchemyError

from .models import Base, User, Group
from ..config.settings import settings

logger = logging.getLogger(__name__)


class DatabaseManager:
    def __init__(self, database_url: str = None):
        self.database_url = database_url or settings.DATABASE_URL
        self.engine = None
        self.SessionLocal = None
        self._initialize_database()

    def _initialize_database(self):
        self.engine = create_engine(
            self.database_url,
            pool_pre_ping=True,
            pool_recycle=300,
            echo=settings.DEBUG,
        )
        self.SessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
            bind=self.engine,
        )
        self.create_tables()
        logger.info("Database initialized successfully")

    def create_tables(self):
        Base.metadata.create_all(bind=self.engine)

    @contextmanager
    def get_session(self):
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            logger.exception("Database session failed")
            raise
        finally:
            session.close()

    def test_connection(self) -> bool:
        try:
            with self.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            return True
        except Exception:
            logger.exception("Database connection test failed")
            return False


class UserRepository:
    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager

    def get_user_by_id(self, user_id: int) -> Optional[User]:
        with self.db_manager.get_session() as session:
            return session.query(User).filter(User.id == user_id).first()

    def create_or_update_user(self, user_data: Dict[str, Any]) -> User:
        user_id = user_data.get("id")
        if user_id is None:
            raise ValueError("user_data must contain an id")

        with self.db_manager.get_session() as session:
            user = session.query(User).filter(User.id == user_id).first()

            if user is None:
                user = User(id=user_id)
                session.add(user)

            allowed_fields = {
                "username", "first_name", "last_name",
                "language_code", "is_bot", "is_premium",
            }
            for key, value in user_data.items():
                if key in allowed_fields:
                    setattr(user, key, value)

            return user

    def update_user_activity(self, user_id: int):
        from datetime import datetime, timezone

        with self.db_manager.get_session() as session:
            user = session.query(User).filter(User.id == user_id).first()
            if user:
                user.last_seen = datetime.now(timezone.utc)

    def increment_user_messages(self, user_id: int):
        with self.db_manager.get_session() as session:
            user = session.query(User).filter(User.id == user_id).first()
            if user:
                user.total_messages = (user.total_messages or 0) + 1


class GroupRepository:
    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager

    def get_group_settings(self, group_id: int) -> Dict[str, Any]:
        with self.db_manager.get_session() as session:
            group = session.query(Group).filter(Group.id == group_id).first()
            if not group:
                return {
                    "features_enabled": dict(settings.FEATURES),
                    "filter_settings": {},
                    "language": "ar",
                    "timezone": "UTC",
                }

            return {
                "features_enabled": group.features_enabled or dict(settings.FEATURES),
                "filter_settings": group.filter_settings or {},
                "language": group.language or "ar",
                "timezone": group.timezone or "UTC",
                "welcome_message": group.welcome_message,
                "rules": group.rules,
            }


# Shared database repositories used by application modules
db_manager = DatabaseManager()
user_repo = UserRepository(db_manager)
group_repo = GroupRepository(db_manager)