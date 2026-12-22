import os
from datetime import date as date_type
from datetime import datetime as datetime_type
from enum import IntFlag
from typing import Annotated, Any, ClassVar

from cryptography.fernet import Fernet
from flask import url_for
from flask_login import UserMixin
from itsdangerous import URLSafeTimedSerializer
from sqlalchemy import BigInteger, ForeignKey, Identity, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from finapp import BaseModel, db, login_manager
from finapp.utils.Serializer import SerializerMixin
from finapp.utils.Sqids import sqids

FERNET_KEY: bytes = os.environ.get("FERNET_KEY", "").encode()


int_pk = Annotated[
    int, mapped_column(BigInteger, Identity(always=True), primary_key=True)
]
str_pk = Annotated[str, mapped_column(primary_key=True)]
user_fk = Annotated[int, mapped_column(ForeignKey("user.id"))]


class AccountAccess(IntFlag):
    NOT_SET = -1
    NONE = 1
    BALANCE = 2
    TRANSACTION = 4
    ALL = BALANCE | TRANSACTION


class AlertType(IntFlag):
    NOT_SET = -1
    NONE = 1
    WEEKLY_SPENDING = 2
    YEAR_END_REPORT = 4
    ALL = WEEKLY_SPENDING | YEAR_END_REPORT


class SqidSerializerMixin(SerializerMixin):
    custom_mappings: ClassVar[dict[str, str]] = {
        "id": "sqid_id",
        "user_id": "sqid_user_id",
    }

    def sqid_id(self) -> str | None:
        return sqids.encode_one(self.id)  # type: ignore

    def sqid_user_id(self) -> str | None:
        return sqids.encode_one(self.user_id)  # type: ignore


class User(BaseModel, UserMixin, SerializerMixin):
    __tablename__ = "user"

    serialize_only = (
        "id",
        "username",
        "email",
        "credentials",
    )

    id: Mapped[int_pk]
    username: Mapped[str] = mapped_column(unique=True)
    email: Mapped[str] = mapped_column(unique=True)
    password: Mapped[str]

    credentials: Mapped["SimpleFINCredentials"] = relationship(
        lazy="joined", viewonly=True
    )

    def get_reset_token(self) -> str:
        s = URLSafeTimedSerializer(os.environ.get("SECRET_KEY", ""))
        return s.dumps({"user_id": self.id})

    @staticmethod
    def verify_reset_token(token, expire_sec: int = 600) -> "User | None":
        s = URLSafeTimedSerializer(os.environ.get("SECRET_KEY", ""))
        try:
            user_id = s.loads(token, max_age=expire_sec).get("user_id")
        except:
            return None
        return db.session.get(User, user_id)

    custom_mappings: ClassVar[dict[str, str]] = {"id": "sqid_id"}

    def sqid_id(self) -> str | None:
        return sqids.encode_one(self.id)


@login_manager.user_loader
def load_user(id) -> User | None:
    return db.session.get(User, int(id))


class Theme(BaseModel, SqidSerializerMixin):
    __tablename__ = "theme"

    serialize_rules = (
        "-id",
        "-user_id",
    )

    id: Mapped[int_pk]
    user_id: Mapped[user_fk]
    theme: Mapped[str | None]  # default, classic, custom, etc...
    mode: Mapped[str | None]  # light, dark
    primary_color: Mapped[str | None]  # red, blue, green, etc...
    background_color: Mapped[str | None]
    color_contrast: Mapped[str | None]  # web-awesome values
    color_palette: Mapped[str | None]  # web-awesome values


class UserSettings(BaseModel, SqidSerializerMixin):
    __tablename__ = "user_settings"

    id: Mapped[int_pk]
    user_id: Mapped[user_fk]
    settings: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, nullable=False
    )


class Budget(BaseModel, SqidSerializerMixin):
    __tablename__ = "budget"

    serialize_rules = (
        "url",
        "edit_url",
        "add_transaction_url",
        "shared_users",
        "delete_url",
        "share_budget_url",
    )

    id: Mapped[int_pk]
    user_id: Mapped[user_fk]
    total: Mapped[float]
    name: Mapped[str]
    is_active: Mapped[bool]
    is_shared: Mapped[bool]

    user: Mapped["User"] = relationship(lazy="joined", viewonly=True)

    shared_users: Mapped[list["User"]] = relationship(
        lazy="joined",
        secondary="shared_budget",
        primaryjoin="SharedBudget.budget_id == Budget.id",
        secondaryjoin="User.id == SharedBudget.user_id",
        uselist=True,
        viewonly=True,
    )

    def url(self) -> str:
        return url_for("viewbudget_bp.view_budget", sqid=self.sqid_id(), name=self.name)

    def edit_url(self) -> str:
        return url_for("editbudget_bp.edit_budget", sqid=self.sqid_id(), name=self.name)

    def add_transaction_url(self) -> str:
        return url_for(
            "transaction_bp.add_transaction", sqid=self.sqid_id(), name=self.name
        )

    def delete_url(self) -> str:
        return url_for(
            "editbudget_bp.delete_budget", sqid=self.sqid_id(), name=self.name
        )

    def share_budget_url(self) -> str:
        return url_for(
            "sharebudget_bp.share_budget", sqid=self.sqid_id(), name=self.name
        )

    # I don't think this will work because of the shared_budget model
    # transactions = relationship("Transaction", uselist=False)

    def __str__(self) -> str:
        return f"{self.name: <30s}|{self.total: >10.2f}"

    def get_share_token(self, recipient_id) -> str:
        s = URLSafeTimedSerializer(os.environ.get("SECRET_KEY", ""))
        return s.dumps({"budget_id": self.id, "recipient_id": recipient_id})

    @staticmethod
    def verify_share_token(token, expire_sec: int = 3600 * 24):
        s = URLSafeTimedSerializer(os.environ.get("SECRET_KEY", ""))

        obj = s.loads(token, max_age=expire_sec)

        return obj


class SharedBudget(BaseModel, SqidSerializerMixin):
    __tablename__ = "shared_budget"

    id: Mapped[int_pk]
    user_id: Mapped[user_fk]
    budget_id: Mapped[int] = mapped_column(ForeignKey("budget.id"))

    budget: Mapped["Budget"] = relationship(lazy="joined", viewonly=True)

    custom_mappings: ClassVar[dict[str, str]] = {
        "id": "sqid_id",
        "user_id": "sqid_user_id",
        "budget_id": "sqid_budget_id",
    }

    def sqid_budget_id(self) -> str | None:
        return sqids.encode_one(self.budget_id)


class Transaction(BaseModel, SqidSerializerMixin):
    __tablename__ = "transaction"

    serialize_rules = (
        "categories",
        "user",
        "budget",
        "edit_url",
        "move_transaction_url",
        "delete_url",
    )

    id: Mapped[int_pk]
    user_id: Mapped[user_fk]
    budget_id: Mapped[int] = mapped_column(ForeignKey("budget.id"))
    name: Mapped[str]
    amount: Mapped[float]
    date: Mapped[date_type]
    is_transfer: Mapped[bool | None]
    paycheck_id: Mapped[int | None] = mapped_column(ForeignKey("paycheck.id"))

    categories: Mapped[list["TransactionCategory"]] = relationship(
        lazy="joined", passive_deletes=True
    )
    user: Mapped["User"] = relationship(lazy="joined", viewonly=True)
    budget: Mapped["Budget"] = relationship(lazy="joined", viewonly=True)

    def sqid_ids(self) -> str:
        return sqids.encode([self.budget_id, self.id])

    def edit_url(self) -> str:
        return url_for("transaction_bp.edit_transaction", sqid=self.sqid_ids())

    def move_transaction_url(self) -> str:
        return url_for("transaction_bp.move_transaction", sqid=self.sqid_ids())

    def delete_url(self) -> str:
        return url_for("transaction_bp.delete_transaction", sqid=self.sqid_ids())

    custom_mappings: ClassVar[dict[str, str]] = {
        "id": "sqid_id",
        "user_id": "sqid_user_id",
        "budget_id": "sqid_budget_id",
    }

    def sqid_budget_id(self) -> str | None:
        return sqids.encode_one(self.budget_id)


class Paycheck(BaseModel, SqidSerializerMixin):
    __tablename__ = "paycheck"

    id: Mapped[int_pk]
    user_id: Mapped[user_fk]
    total: Mapped[float]
    date: Mapped[date_type]

    transactions: Mapped[list["Transaction"]] = relationship(
        lazy="joined", viewonly=True
    )


class Category(BaseModel, SqidSerializerMixin):
    __tablename__ = "category"
    __table_args__ = (UniqueConstraint("user_id", "name"),)

    serialize_rules = ("edit_url",)

    id: Mapped[int_pk]
    user_id: Mapped[user_fk]
    name: Mapped[str]
    color: Mapped[str]
    is_active: Mapped[bool]

    def edit_url(self) -> str:
        return url_for("category_bp.update_category", sqid=self.sqid_id())


class TransactionCategory(BaseModel, SqidSerializerMixin):
    __tablename__ = "transaction_category"
    __table_args__ = (UniqueConstraint("transaction_id", "category_id"),)

    id: Mapped[int_pk]
    user_id: Mapped[user_fk]
    transaction_id: Mapped[int] = mapped_column(
        ForeignKey("transaction.id", ondelete="CASCADE")
    )
    category_id: Mapped[int] = mapped_column(ForeignKey("category.id"))

    category: Mapped["Category"] = relationship(lazy="joined", viewonly=True)

    custom_mappings: ClassVar[dict[str, str]] = {
        "id": "sqid_id",
        "user_id": "sqid_user_id",
        "transaction_id": "sqid_transaction_id",
        "category_id": "sqid_category_id",
    }

    def sqid_transaction_id(self) -> str | None:
        return sqids.encode_one(self.transaction_id)

    def sqid_category_id(self) -> str | None:
        return sqids.encode_one(self.category_id)


class SimpleFINCredentials(BaseModel, SqidSerializerMixin):
    __tablename__ = "simplefin_credentials"

    serialize_only = (
        "id",
        "user_id",
        "exists",
    )

    id: Mapped[int_pk]
    user_id: Mapped[user_fk]
    username: Mapped[str]  # encrypted
    password: Mapped[str]  # encrypted

    # TODO: Add an option to keep or delete old transactions
    # keep_old_transactions: Mapped[bool]
    # @property
    # def delete_old_transactions(self):
    #     return not self.keep_old_transactions

    @property
    def exists(self) -> bool:
        return len(self.username) > 0 and len(self.password) > 0

    @staticmethod
    def encrypt_credentials(username, password) -> tuple[str, str]:
        f = Fernet(FERNET_KEY)

        username_bytes = username.encode()
        password_bytes = password.encode()

        encrypted_username = f.encrypt(username_bytes)
        encrypted_password = f.encrypt(password_bytes)

        return encrypted_username.decode(), encrypted_password.decode()

    def decrypt_credentials(self) -> tuple[str, str]:
        f = Fernet(FERNET_KEY)

        username_decrypted = f.decrypt(self.username)
        password_decrypted = f.decrypt(self.password)

        return username_decrypted.decode(), password_decrypted.decode()


class SimpleFINOrganization(BaseModel, SerializerMixin):
    __tablename__ = "simplefin_organization"

    serialize_rules = ("-id",)

    id: Mapped[int_pk]
    simplefin_id: Mapped[str] = mapped_column(unique=True, index=True)
    name: Mapped[str]
    domain: Mapped[str]
    sfin_url: Mapped[str]
    url: Mapped[str]


class SimpleFINAccount(BaseModel, SerializerMixin):
    __tablename__ = "simplefin_account"

    serialize_rules = (
        "update_account_access_type_url",
        "update_account_name",
        "-id",
    )

    id: Mapped[str_pk]
    user_id: Mapped[user_fk]
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("simplefin_organization.id")
    )
    name: Mapped[str]
    currency: Mapped[str]
    balance: Mapped[float]
    available_balance: Mapped[float | None]
    balance_date: Mapped[date_type]

    type: Mapped[
        int | None
    ]  # this is for me to define the account. CC, checking, savings, etc.
    access_type: Mapped[
        int | None
    ]  # AccountAccess. this is for me to maybe include transactions or only balance data, etc.

    last_synced_account: Mapped[datetime_type | None]
    last_synced_transactions: Mapped[datetime_type | None]

    organization: Mapped["SimpleFINOrganization"] = relationship(
        lazy="joined", viewonly=True
    )

    @property
    def access(self) -> AccountAccess:
        return AccountAccess(self.access_type)

    @access.setter
    def access(self, value) -> None:
        self.access_type = int(value)

    def update_account_access_type_url(self) -> str:
        return url_for("simplefin_bp.update_account_access_type", id=self.id)

    def update_account_name(self) -> str:
        return url_for("simplefin_bp.update_account_name", id=self.id)


class PendingTransaction(BaseModel, SqidSerializerMixin):
    __tablename__ = "pending_transaction"

    serialize_rules = (
        "convert_pending_transaction_url",
        "delete_pending_transaction_url",
    )

    id: Mapped[int_pk]
    simplefin_id: Mapped[str] = mapped_column(unique=True, index=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("simplefin_account.id"))
    user_id: Mapped[user_fk]
    name: Mapped[str]
    amount: Mapped[float]
    date: Mapped[date_type]

    account: Mapped["SimpleFINAccount"] = relationship(lazy="joined", viewonly=True)

    def convert_pending_transaction_url(self) -> str:
        return url_for("simplefin_bp.convert_pending_transaction", id=self.id)

    def delete_pending_transaction_url(self) -> str:
        return url_for("simplefin_bp.delete_pending_transaction", id=self.id)


class CompletedTransaction(BaseModel, SerializerMixin):
    __tablename__ = "completed_transaction"

    id: Mapped[int_pk]

    simplefin_id: Mapped[str] = mapped_column(unique=True, index=True)
    transaction_id: Mapped[int | None] = mapped_column(
        # Deleting the Transaction deletes this row, so the SFT resurfaces as pending
        ForeignKey("transaction.id", ondelete="CASCADE"),
    )

    account_id: Mapped[str] = mapped_column(ForeignKey("simplefin_account.id"))
    user_id: Mapped[user_fk]
    name: Mapped[str]
    amount: Mapped[float]
    date: Mapped[date_type]


class SimpleFINTransaction(BaseModel, SerializerMixin):
    __tablename__ = "simplefin_transaction"

    serialize_rules = ("-id",)

    id: Mapped[str] = mapped_column(primary_key=True)

    posted: Mapped[int]  # UNIX epoch timestamp
    amount: Mapped[str]  # numeric string
    description: Mapped[str]

    transacted_at: Mapped[int | None]  # UNIX epoch timestamp
    pending: Mapped[bool | None]

    account_id: Mapped[str] = mapped_column(ForeignKey("simplefin_account.id"))
    user_id: Mapped[user_fk]

    user: Mapped["User"] = relationship(lazy="joined", viewonly=True)
    account: Mapped["SimpleFINAccount"] = relationship(lazy="joined", viewonly=True)


class AccountBalance(BaseModel, SqidSerializerMixin):
    __tablename__ = "simplefin_account_balance"
    __table_args__ = (UniqueConstraint("account_id", "date"),)

    id: Mapped[int_pk]
    account_id: Mapped[str] = mapped_column(ForeignKey("simplefin_account.id"))
    user_id: Mapped[user_fk]
    balance: Mapped[float]
    date: Mapped[date_type]


class Alert(BaseModel, SqidSerializerMixin):
    __tablename__ = "alert"

    id: Mapped[int_pk]
    user_id: Mapped[user_fk]

    alert_type: Mapped[int | None]  # AlertType

    @property
    def alert(self) -> AlertType:
        return AlertType(self.alert_type)
