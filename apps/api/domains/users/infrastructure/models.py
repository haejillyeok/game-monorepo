from sqlalchemy import Text
from sqlalchemy.orm import Mapped, mapped_column

from storage.base import Base


class UserRow(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    display_name: Mapped[str] = mapped_column(Text)
