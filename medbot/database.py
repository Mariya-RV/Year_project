"""ORM и запросы к истории. Изображения и полный текст OCR не сохраняются."""

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Index, String, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (Index("ix_predictions_owner_id", "owner", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[str] = mapped_column(String(80))
    model: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    results: Mapped[list["Reading"]] = relationship(
        cascade="all, delete-orphan", order_by="Reading.id", lazy="selectin"
    )


class Reading(Base):
    __tablename__ = "readings"

    id: Mapped[int] = mapped_column(primary_key=True)
    prediction_id: Mapped[int] = mapped_column(
        ForeignKey("predictions.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str]
    value: Mapped[str]


def save_prediction(db: Session, owner: str, model: str, pairs: list[dict]) -> Prediction:
    record = Prediction(owner=owner, model=model, results=[Reading(**pair) for pair in pairs])
    db.add(record)
    db.commit()
    return record


def list_predictions(
    db: Session, owner: str, model: str | None, indicator: str | None, limit: int, offset: int
) -> list[Prediction]:
    query = select(Prediction).where(Prediction.owner == owner)
    if model is not None:
        query = query.where(Prediction.model == model)
    if indicator is not None:
        # EXISTS не размножает страницы с повторяющимися названиями показателей.
        query = query.where(Prediction.results.any(Reading.name == indicator))
    return list(db.scalars(query.order_by(Prediction.id).offset(offset).limit(limit)))


def delete_prediction(db: Session, record: Prediction) -> None:
    db.delete(record)
    db.commit()
