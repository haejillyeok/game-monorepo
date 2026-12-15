from sqlalchemy import Text
from sqlalchemy.orm import Mapped, mapped_column

from storage.base import Base


class RoomRow(Base):
    __tablename__ = "rooms"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    members: Mapped[str] = mapped_column(Text)
    ready_guests: Mapped[str] = mapped_column(Text)
    password_hash: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int]
