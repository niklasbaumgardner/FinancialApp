from collections.abc import Sequence

from flask_login import current_user
from sqlalchemy import and_, delete, insert, select, update

from finapp import db
from finapp.models import Category, TransactionCategory
from finapp.queries import user_queries

##
## Category queries
##


def create_category(name, color) -> None:
    stmt = insert(Category).values(
        user_id=current_user.id, name=name.strip(), color=color, is_active=True
    )
    db.session.execute(stmt)
    db.session.commit()


def get_shared_categories(user_ids: list[int]) -> Sequence[Category]:
    return db.session.scalars(
        select(Category).where(Category.user_id.in_(user_ids))
    ).all()


def get_categories() -> Sequence[Category]:
    users = user_queries.get_shared_users_for_all_budgets()

    return get_shared_categories([u.id for u in users])


##
## TransactionCategory queries
##


def bulk_add_transaction_categories(
    user_id, transaction_id, category_ids, commit: bool = True
) -> None:
    t_categories = [
        {"user_id": user_id, "transaction_id": transaction_id, "category_id": c_id}
        for c_id in category_ids
    ]

    stmt = insert(TransactionCategory).values(t_categories)
    db.session.execute(stmt)

    if commit:
        db.session.commit()


def bulk_delete_transaction_categories(
    transaction_id, category_ids, commit: bool = True
) -> None:
    stmt = delete(TransactionCategory).where(
        and_(
            TransactionCategory.transaction_id == transaction_id,
            TransactionCategory.category_id.in_(category_ids),
        ),
    )

    db.session.execute(stmt)

    if commit:
        db.session.commit()


def can_modify_categories(category_ids) -> bool:
    if type(category_ids) is not set:
        category_ids = set(category_ids)

    shared_user_ids = [u.id for u in user_queries.get_shared_users_for_all_budgets()]

    stmt = select(Category.id).where(
        and_(Category.id.in_(category_ids), Category.user_id.in_(shared_user_ids))
    )
    db_category_ids = db.session.execute(stmt).scalars()

    return set(db_category_ids) == category_ids


def update_category(category_id, name=None, is_active=None):
    if can_modify_categories({category_id}):
        update_dict = {}
        if name is not None:
            update_dict["name"] = name.strip()
        if is_active is not None:
            update_dict["is_active"] = is_active

        stmt = update(Category).where(Category.id == category_id).values(update_dict)

        db.session.execute(stmt)
        db.session.commit()


def get_duplicate_category_by_name(name) -> Category | None:
    return db.session.scalars(
        select(Category).where(Category.name == name.strip()).limit(1)
    ).first()
