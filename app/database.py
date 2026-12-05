"""Durable records shared by replicas. No task context lives in replica memory."""
from sqlalchemy import (create_engine, event, String, Integer, Text, Boolean,
                        ForeignKey, UniqueConstraint, CheckConstraint)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

class Base(DeclarativeBase):
    pass

class Shopper(Base):
    __tablename__ = "shoppers"
    subject: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    limit_cents: Mapped[int] = mapped_column(Integer, default=5000)

class PaymentReference(Base):
    __tablename__ = "payment_references"
    reference: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("shoppers.subject"))

class Product(Base):
    __tablename__ = "products"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String)
    package: Mapped[str] = mapped_column(String)
    servings: Mapped[int] = mapped_column(Integer)
    organic: Mapped[bool] = mapped_column(Boolean)
    seasonal: Mapped[bool] = mapped_column(Boolean)
    price_cents: Mapped[int] = mapped_column(Integer)
    available: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (CheckConstraint("price_cents > 0 AND servings > 0"),)

class Task(Base):
    __tablename__ = "tasks"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("shoppers.subject"))
    request_text: Mapped[str] = mapped_column(Text)
    budget_cents: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String, default="awaiting_approval")
    created_at: Mapped[int] = mapped_column(Integer)

class Offer(Base):
    __tablename__ = "offers"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"))
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"))
    quantity: Mapped[int] = mapped_column(Integer)
    total_cents: Mapped[int] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer, default=1)
    expires_at: Mapped[int] = mapped_column(Integer)

class OfferLine(Base):
    """Authoritative basket contents; older single-product offers need no lines."""
    __tablename__ = "offer_lines"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    offer_id: Mapped[str] = mapped_column(ForeignKey("offers.id"), index=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price_cents: Mapped[int] = mapped_column(Integer)
    __table_args__ = (CheckConstraint("quantity > 0 AND unit_price_cents > 0"),)

class OfferSnapshot(Base):
    __tablename__ = 'offer_snapshots'
    offer_id: Mapped[str] = mapped_column(ForeignKey('offers.id'), primary_key=True)
    contents_json: Mapped[str] = mapped_column(Text)
    catalog_hash: Mapped[str] = mapped_column(String)

class Order(Base):
    __tablename__ = "orders"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"), unique=True)
    owner: Mapped[str] = mapped_column(ForeignKey("shoppers.subject"))
    offer_id: Mapped[str] = mapped_column(ForeignKey("offers.id"))
    offer_version: Mapped[int] = mapped_column(Integer)
    payment_reference: Mapped[str] = mapped_column(ForeignKey("payment_references.reference"))
    total_cents: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String, default="USD")
    approved_max_cents: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[int] = mapped_column(Integer)
    created_by_replica: Mapped[str] = mapped_column(String)

class RetryRecord(Base):
    __tablename__ = "retry_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("shoppers.subject"))
    key: Mapped[str] = mapped_column(String)
    request_hash: Mapped[str] = mapped_column(String)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"))
    __table_args__ = (UniqueConstraint("owner", "key"),)

class TaskEvent(Base):
    __tablename__ = "task_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"), index=True)
    kind: Mapped[str] = mapped_column(String)
    replica: Mapped[str] = mapped_column(String)
    created_at: Mapped[int] = mapped_column(Integer)

class ProductSource(Base):
    __tablename__ = "product_sources"
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), primary_key=True)
    metadata_json: Mapped[str] = mapped_column(Text)

class TaskNeed(Base):
    __tablename__ = "task_needs"
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"), primary_key=True)
    constraints_json: Mapped[str] = mapped_column(Text)
    interpreter: Mapped[str] = mapped_column(String)

class ProductSearch(Base):
    __tablename__ = 'product_search'
    product_id: Mapped[str] = mapped_column(ForeignKey('products.id'), primary_key=True)
    search_text: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String, index=True)
    brand: Mapped[str] = mapped_column(String)

class TaskDialog(Base):
    __tablename__ = 'task_dialogs'
    task_id: Mapped[str] = mapped_column(ForeignKey('tasks.id'), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    draft_json: Mapped[str] = mapped_column(Text)
    __table_args__ = (CheckConstraint('revision > 0'),)

class TaskTurn(Base):
    __tablename__ = 'task_turns'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[str] = mapped_column(ForeignKey('tasks.id'), index=True)
    role: Mapped[str] = mapped_column(String)
    content: Mapped[str] = mapped_column(Text)
    revision: Mapped[int] = mapped_column(Integer)
    replica: Mapped[str] = mapped_column(String)
    created_at: Mapped[int] = mapped_column(Integer)
    message_key: Mapped[str | None] = mapped_column(String, nullable=True)
    request_hash: Mapped[str | None] = mapped_column(String, nullable=True)
    __table_args__ = (UniqueConstraint('task_id', 'message_key'),)

class Database:
    def __init__(self, url: str):
        sqlite = url.startswith("sqlite")
        self.engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 15} if sqlite else {},
                                    pool_pre_ping=True)
        if sqlite:
            @event.listens_for(self.engine, "connect")
            def sqlite_settings(connection, _):
                connection.execute("PRAGMA foreign_keys=ON")
                connection.execute("PRAGMA journal_mode=WAL")
        self.sessions = sessionmaker(self.engine, expire_on_commit=False)

    def initialize(self):
        # Demo bootstrap only. Add Alembic migrations before evolving deployed schemas.
        Base.metadata.create_all(self.engine)

    def write_transaction(self):
        """Serialize SQLite preview writers; PostgreSQL also uses task row locks."""
        session = self.sessions()
        if self.engine.dialect.name == "sqlite":
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        return session
