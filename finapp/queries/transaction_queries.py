import os
from datetime import date, timedelta

from flask_login import current_user
from sqlalchemy import (
    FLOAT,
    Date,
    String,
    cast,
    delete,
    extract,
    insert,
    select,
    update,
)
from sqlalchemy.orm import noload
from sqlalchemy.sql import and_, func, or_
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.sql.selectable import Select

from finapp import db
from finapp.models import (
    Budget,
    Category,
    CompletedTransaction,
    PendingTransaction,
    SimpleFINTransaction,
    Transaction,
    TransactionCategory,
    User,
)
from finapp.queries import (
    budget_queries,
    category_queries,
    user_queries,
)
from finapp.utils.Sqids import sqids

## Helper functions
##


def paginate_query(stmt, page, page_size: int = 10):
    # transactions = transactions.paginate(page=page, per_page=10)
    total = db.session.execute(
        select(func.count()).select_from(stmt.subquery())
    ).scalar_one()

    subq = stmt.subquery()
    total_sum = db.session.execute(select(func.sum(subq.c.amount))).scalar_one()

    num_pages = max(1, ((total - 1) // page_size) + 1)

    page = min(num_pages, max(page, 1))
    stmt = stmt.limit(page_size).offset((page - 1) * page_size)
    transactions = db.session.scalars(stmt).unique().all()
    return (transactions, total, page, num_pages, total_sum)


##
## Transaction queries
##


def get_transaction_query(
    transaction_id,
    selection=None,
    skip_no_load: bool = False,
    include_budget: bool = False,
):
    if selection is None:
        selection = [Transaction]

    budget_ids = [b.id for b in budget_queries.get_budgets()]

    transaction_query = select(*selection).where(
        and_(
            Transaction.id == transaction_id,
            Transaction.budget_id.in_(budget_ids),
        )
    )

    if skip_no_load:
        return transaction_query

    if not include_budget:
        transaction_query = transaction_query.options(noload(Transaction.budget))

    return transaction_query


def get_transactions_query(
    include_budget: bool = False, selection=None, skip_no_load: bool = False, stmt=None
):
    if selection is None:
        selection = [Transaction]

    if stmt is None:
        stmt = select(*selection)

    budget_ids = [b.id for b in budget_queries.get_budgets()]

    transactions_query = stmt.where(Transaction.budget_id.in_(budget_ids))

    if skip_no_load:
        return transactions_query

    if not include_budget:
        transactions_query = transactions_query.options(noload(Transaction.budget))

    return transactions_query


def get_transactions_for_budget_query(budget_id):
    return get_transactions_query().where(Transaction.budget_id == budget_id)


def create_transaction(
    user_id,
    name,
    amount,
    date,
    budget_id,
    is_transfer: bool = False,
    categories=None,
    paycheck_id=None,
    commit: bool = True,
):
    user_ids = [id for id in {user_id, current_user.id} if id is not None]
    transaction_id = None

    can_add_transaction = True
    for u_id in user_ids:
        can_modify = budget_queries.can_user_modify_budget(
            budget_id=budget_id, user_id=u_id
        )
        can_add_transaction = can_add_transaction and can_modify

    if (
        can_add_transaction
        and name is not None
        and amount is not None
        and date is not None
    ):
        stmt = insert(Transaction).values(
            name=name.strip(),
            budget_id=budget_id,
            user_id=user_id,
            amount=amount,
            date=date,
            is_transfer=is_transfer,
            paycheck_id=paycheck_id,
        )
        result = db.session.execute(stmt)
        db.session.flush()
        transaction_id = result.inserted_primary_key.id

        if categories:
            category_queries.bulk_add_transaction_categories(
                user_id=user_id,
                transaction_id=transaction_id,
                category_ids=categories,
                commit=False,
            )

        budget_queries.update_budget_total(budget_id=budget_id, commit=False)

        if commit:
            db.session.commit()

    return transaction_id


def bulk_create_transactions(transactions, commit: bool = True) -> None:
    budget_ids: set[int] = {t["budget_id"] for t in transactions}
    if budget_queries.can_modify_budgets(budget_ids=budget_ids):
        stmt = (
            insert(Transaction)
            .values(transactions)
            .returning(Transaction.budget_id, Transaction.id)
        )
        db.session.execute(stmt)

        for budget_id in budget_ids:
            budget_queries.update_budget_total(budget_id=budget_id, commit=False)

        if commit:
            db.session.commit()


def get_transaction(transaction_id, include_budget: bool = False):
    return db.session.scalars(
        get_transaction_query(
            transaction_id=transaction_id, include_budget=include_budget
        ).limit(1)
    ).first()


def get_first_transaction_date():
    transaction = db.session.scalars(
        get_transactions_query().order_by(Transaction.date.asc()).limit(1)
    ).first()

    return transaction.date


def can_modify_transaction(transaction_id):
    stmt = get_transaction_query(
        transaction_id=transaction_id,
        selection=[func.count(Transaction.id)],
        skip_no_load=True,
    )

    transaction = db.session.execute(stmt).scalar_one()

    return transaction > 0


def sort_transactions(sort_by, transactions_query):
    if not sort_by or sort_by.get("date") == "desc":
        transactions_query = transactions_query.order_by(
            Transaction.date.desc(), Transaction.id.desc()
        )
    elif sort_by.get("date") == "asc":
        transactions_query = transactions_query.order_by(
            Transaction.date.asc(), Transaction.id.asc()
        )
    elif sort_by.get("name") == "desc":
        transactions_query = transactions_query.order_by(
            Transaction.name.desc(), Transaction.id.desc()
        )
    elif sort_by.get("name") == "asc":
        transactions_query = transactions_query.order_by(
            Transaction.name.asc(), Transaction.id.desc()
        )
    elif sort_by.get("amount") == "desc":
        transactions_query = transactions_query.order_by(
            Transaction.amount.desc(), Transaction.id.desc()
        )
    elif sort_by.get("amount") == "asc":
        transactions_query = transactions_query.order_by(
            Transaction.amount.asc(), Transaction.id.desc()
        )
    else:
        transactions_query = transactions_query.order_by(
            Transaction.date.desc(), Transaction.id.desc()
        )

    return transactions_query


def get_recent_transactions(limit=None, include_total: bool = False):
    stmt = get_transactions_query(include_budget=True).order_by(
        Transaction.date.desc(), Transaction.id.desc()
    )

    if limit and limit > 0:
        stmt = stmt.limit(limit)

    total = None
    if include_total:
        total_stmt = get_transactions_query(
            selection=[func.count(Transaction.id)], skip_no_load=True
        )
        total = db.session.execute(total_stmt).scalar_one()

    return db.session.scalars(stmt).unique().all(), total


def get_transactions(
    budget_id,
    start_date=None,
    end_date=None,
    include_transfers: bool = True,
    page: int = 1,
    sort_by=None,
    paginate: bool = False,
    query: bool = False,
):
    stmt = get_transactions_for_budget_query(budget_id=budget_id)

    stmt = sort_transactions(sort_by=sort_by, transactions_query=stmt)

    if not include_transfers:
        stmt = stmt.where(
            or_(Transaction.is_transfer.is_(False), Transaction.is_transfer.is_(None))
        )

    if start_date:
        stmt = stmt.where(Transaction.date >= start_date)

    if end_date:
        stmt = stmt.where(Transaction.date <= end_date)

    if paginate:
        return paginate_query(stmt=stmt, page=page)
    elif query:
        return stmt
    else:
        return db.session.scalars(stmt).unique().all()


def get_transactions_for_month(
    budget_id: int,
    month,
    year,
    include_transfers: bool = True,
    page: int = 1,
    sort_by=None,
    paginate: bool = False,
    query: bool = False,
):
    stmt = get_transactions(
        budget_id=budget_id,
        include_transfers=include_transfers,
        page=page,
        sort_by=sort_by,
        query=True,
    )

    stmt = stmt.where(
        and_(
            extract("month", Transaction.date) == month,
            extract("year", Transaction.date) == year,
        )
    )

    if paginate:
        return paginate_query(stmt=stmt, page=page)
    elif query:
        return stmt
    else:
        return db.session.scalars(stmt).unique().all()


def get_transactions_for_year(
    budget_id: int,
    year: int,
    include_transfers: bool = True,
    page: int = 1,
    sort_by=None,
    paginate: bool = False,
    query: bool = False,
    transactions=None,
):
    stmt = get_transactions(
        budget_id=budget_id,
        include_transfers=include_transfers,
        page=page,
        sort_by=sort_by,
        query=True,
    )

    stmt = stmt.where(
        extract("year", Transaction.date) == year,
    )

    if paginate:
        return paginate_query(stmt=stmt, page=page)
    elif query:
        return stmt
    else:
        return db.session.scalars(stmt).unique().all()


def update_transaction(
    budget_id: int,
    transaction_id: int,
    new_budget_id=None,
    user_id=None,
    name=None,
    amount=None,
    date=None,
    is_transfer=None,
    categories_added=None,
    categories_deleted=None,
) -> None:
    user_ids = [id for id in {user_id, current_user.id} if id is not None]
    budget_ids = [id for id in {budget_id, new_budget_id} if id is not None]

    can_add_transaction = True
    for u_id in user_ids:
        can_modify = budget_queries.can_user_modify_budgets(
            budget_ids=budget_ids, user_id=u_id
        )
        can_add_transaction = can_add_transaction and can_modify

    if can_add_transaction:
        should_update_budget_total = set()
        # update_paycheck = False

        update_dict = {}

        if new_budget_id is not None and new_budget_id != budget_id:
            update_dict["budget_id"] = new_budget_id
            should_update_budget_total.add(new_budget_id)
            should_update_budget_total.add(budget_id)
        if user_id is not None:
            update_dict["user_id"] = user_id
        if name is not None:
            update_dict["name"] = name.strip()
        if amount is not None:
            update_dict["amount"] = amount
            should_update_budget_total.add(budget_id)
        # if Transaction.paycheck_id:
        #     update_paycheck = True
        if date is not None:
            update_dict["date"] = date
        if is_transfer is not None:
            update_dict["is_transfer"] = is_transfer
        if categories_added and len(categories_added) > 0:
            category_queries.bulk_add_transaction_categories(
                user_id=user_id,
                transaction_id=transaction_id,
                category_ids=categories_added,
                commit=False,
            )

        if categories_deleted and len(categories_deleted) > 0:
            category_queries.bulk_delete_transaction_categories(
                transaction_id=transaction_id,
                category_ids=categories_deleted,
                commit=False,
            )

        stmt = (
            update(Transaction)
            .where(Transaction.id == transaction_id)
            .values(update_dict)
        )

        db.session.execute(stmt)

        for id in should_update_budget_total:
            budget_queries.update_budget_total(budget_id=id, commit=False)

        # if update_paycheck:
        #     paycheck_queries.update_paycheck(transaction.paycheck_id, commit=False)

        db.session.commit()


def bulk_update_transactions_budget(old_budget_id, new_budget_id) -> None:
    if budget_queries.can_modify_budget(
        budget_id=old_budget_id
    ) and budget_queries.can_modify_budget(budget_id=new_budget_id):
        stmt = (
            update(Transaction)
            .where(Transaction.budget_id == old_budget_id)
            .values(budget_id=new_budget_id)
        )
        db.session.execute(stmt)
        db.session.commit()


def delete_transaction(transaction_id: int, budget_id) -> None:
    if can_modify_transaction(transaction_id=transaction_id):
        stmt = delete(Transaction).where(Transaction.id == transaction_id)
        db.session.execute(stmt)

        budget_queries.update_budget_total(budget_id=budget_id, commit=False)
        db.session.commit()


def bulk_delete_transactions_for_budget(budget_id) -> None:
    if budget_queries.can_modify_budget(budget_id=budget_id):
        stmt = delete(Transaction).where(Transaction.budget_id == budget_id)
        db.session.execute(stmt)
        db.session.commit()


def transaction_category_query(category_id) -> Select[tuple[TransactionCategory]]:
    return select(TransactionCategory).where(
        Transaction.id == TransactionCategory.transaction_id,
        category_id == TransactionCategory.category_id,
    )


def search(
    budget_id,
    name,
    categories,
    start_date,
    end_date,
    amount,
    min_amount,
    max_amount,
    page,
    month,
    year,
    ytd,
    sort_by,
):
    stmt = None

    # TODO: Refactor this. Ternary is used because we don't want to query the entire db if no filters are applied.
    if name:
        stmt = (
            stmt.where(
                or_(Transaction.name.ilike(f"%{search_name}%") for search_name in name)
            )
            if stmt is not None
            else select(Transaction).where(
                or_(Transaction.name.ilike(f"%{search_name}%") for search_name in name)
            )
        )

    if amount is not None:
        stmt = (
            stmt.where(Transaction.amount == amount)
            if stmt is not None
            else select(Transaction).where(Transaction.amount == amount)
        )
    else:
        if min_amount is not None:
            stmt = (
                stmt.where(Transaction.amount >= min_amount)
                if stmt is not None
                else select(Transaction).where(Transaction.amount >= min_amount)
            )
        if max_amount is not None:
            stmt = (
                stmt.where(Transaction.amount <= max_amount)
                if stmt is not None
                else select(Transaction).where(Transaction.amount <= max_amount)
            )
    if categories:
        stmt = (
            stmt.join(
                TransactionCategory,
                Transaction.id == TransactionCategory.transaction_id,
            ).where(
                and_(
                    Transaction.id == TransactionCategory.transaction_id,
                    TransactionCategory.category_id.in_(categories),
                )
            )
            if stmt is not None
            else select(Transaction)
            .join(
                TransactionCategory,
                Transaction.id == TransactionCategory.transaction_id,
            )
            .where(
                and_(
                    Transaction.id == TransactionCategory.transaction_id,
                    TransactionCategory.category_id.in_(categories),
                )
            )
        )

    if start_date is not None:
        stmt = (
            stmt.where(Transaction.date >= start_date)
            if stmt is not None
            else select(Transaction).where(Transaction.date >= start_date)
        )
    if end_date is not None:
        stmt = (
            stmt.where(Transaction.date <= end_date)
            if stmt is not None
            else select(Transaction).where(Transaction.date <= end_date)
        )

    if stmt is not None:
        if ytd:
            stmt = stmt.where(
                extract("year", Transaction.date) == year,
            )
        elif month:
            stmt = stmt.where(
                extract("month", Transaction.date) == month,
                extract("year", Transaction.date) == year,
            )

        stmt = get_transactions_query(stmt=stmt)

        stmt = stmt.where(Transaction.budget_id == budget_id)

        search_sum = db.session.execute(
            select(func.sum(stmt.subquery().c.amount))
        ).scalar_one()

        stmt = sort_transactions(sort_by=sort_by, transactions_query=stmt)

        items, total, page, num_pages, _ = paginate_query(stmt=stmt, page=page)

        if total > 0:
            return (
                items,
                total,
                page,
                num_pages,
                search_sum,
            )

    # I want to return the number of pages as 1
    return ([], 0, 1, 1, 0)


def data_grid(sort, filters, search, page, page_size):
    stmt = get_transactions_query(include_budget=True)

    joined = set()

    def join_once(
        stmt,
        model: type[Budget] | type[TransactionCategory] | type[User] | type[Category],
        join_condition: ColumnElement[bool],
    ):
        if model in joined:
            return stmt
        joined.add(model)

        return stmt.join(model, join_condition)

    def is_number(str_num):
        try:
            float(str_num)
            return True
        except ValueError:
            return False

    def is_date_string(string):
        # TODO: format in db is YYYY-MM-DD
        nums = string.replace("-", "/").split("/")
        for num in nums:
            if not num.isdigit():
                return False
        return True

    if len(sort) > 0:
        for o in sort:
            # TODO: sort by categgory names
            if o["id"] == "budget":
                stmt = join_once(
                    stmt,
                    Budget,
                    Transaction.budget_id == Budget.id,
                )
                if o["desc"]:
                    stmt = stmt.order_by(Budget.name.desc())
                else:
                    stmt = stmt.order_by(Budget.name.asc())
            elif o["id"] == "user":
                stmt = join_once(
                    stmt,
                    User,
                    Transaction.user_id == User.id,
                )
                if o["desc"]:
                    stmt = stmt.order_by(User.username.desc())
                else:
                    stmt = stmt.order_by(User.username.asc())
            else:
                if o["desc"]:
                    stmt = stmt.order_by(getattr(Transaction, o["id"]).desc())
                else:
                    stmt = stmt.order_by(getattr(Transaction, o["id"]).asc())
    else:
        stmt = stmt.order_by(Transaction.date.desc(), Transaction.id.desc())

    for o in filters:
        value = o["value"]
        if type(value) == str:
            value = value.strip()
            if o["id"] == "budget":
                stmt = join_once(
                    stmt,
                    Budget,
                    Transaction.budget_id == Budget.id,
                ).where(Budget.name.ilike(f"%{value}%"))

            elif o["id"] == "user":
                stmt = join_once(
                    stmt,
                    User,
                    Transaction.user_id == User.id,
                ).where(User.username.ilike(f"%{value}%"))

            else:
                stmt = stmt.where(getattr(Transaction, o["id"]).ilike(f"%{value}%"))
        elif o["id"] == "amount":
            first, second = value
            if first is not None:
                stmt = stmt.where(getattr(Transaction, o["id"]) >= first)
            if second is not None:
                stmt = stmt.where(getattr(Transaction, o["id"]) <= second)

        elif o["id"] == "date":
            first, second = value
            if first is not None:
                stmt = stmt.where(getattr(Transaction, o["id"]) >= cast(first, Date))
            if second is not None:
                stmt = stmt.where(getattr(Transaction, o["id"]) <= cast(second, Date))

        elif o["id"] == "categories":
            stmt = join_once(
                stmt,
                TransactionCategory,
                Transaction.id == TransactionCategory.transaction_id,
            ).where(
                TransactionCategory.category_id.in_(sqids.decode_list(value)),
            )

    if search:
        search_list = [Transaction.name.ilike(f"%{search}%")]

        if is_number(search):
            search_list.append(Transaction.amount.cast(String).ilike(f"%{search}%"))
        if search.isdigit() or is_date_string(search):
            search_list.append(Transaction.date.cast(String).ilike(f"%{search}%"))

        stmt = join_once(
            stmt,
            Budget,
            Transaction.budget_id == Budget.id,
        )

        stmt = join_once(
            stmt,
            User,
            Transaction.user_id == User.id,
        )

        category_stmt = (
            select(1)
            .select_from(TransactionCategory)
            .join(Category, Category.id == TransactionCategory.category_id)
            .where(
                Transaction.id == TransactionCategory.transaction_id,
                Category.name.ilike(f"%{search}%"),
            )
            .exists()
        )

        stmt = stmt.where(
            or_(
                *search_list,
                Budget.name.ilike(f"%{search}%"),
                User.username.ilike(f"%{search}%"),
                category_stmt,
            )
        )

    return paginate_query(stmt=stmt, page=page, page_size=20)


def __find_sft_candidates(shared_user_ids):
    def completed_sft_stmt(*conditions):
        return (
            select(CompletedTransaction.id)
            .where(
                and_(
                    CompletedTransaction.simplefin_id == SimpleFINTransaction.id,
                    CompletedTransaction.user_id.in_(shared_user_ids),
                    *conditions,
                )
            )
            .exists()
        )

    # Conversions after this date always store transaction_id, so an unlinked
    # completed SFT dated after it must be a dismissal, not a legacy conversion.
    LEGACY_UNLINKED_CUTOFF = date(2026, 11, 25)

    # Fully resolved completed SFTs: linked to a transaction, or dismissed
    # after the cutoff. Skip them.
    linked_completed_stmt = completed_sft_stmt(
        or_(
            CompletedTransaction.transaction_id.is_not(None),
            CompletedTransaction.date > LEGACY_UNLINKED_CUTOFF,
        )
    )
    # Legacy unlinked completed SFTs (converted before transaction_id was
    # stored, or dismissed) still take part in matching so they consume the
    # transaction they created, but are never reported as missing.
    unlinked_completed_stmt = completed_sft_stmt(
        CompletedTransaction.transaction_id.is_(None),
        CompletedTransaction.date <= LEGACY_UNLINKED_CUTOFF,
    )

    # (2) Transactions already linked to a completed SFT can't be claimed again
    linked_transaction_stmt = (
        select(CompletedTransaction.id)
        .where(
            and_(
                CompletedTransaction.transaction_id == Transaction.id,
                CompletedTransaction.user_id.in_(shared_user_ids),
            )
        )
        .exists()
    )

    column_date = func.coalesce(
        SimpleFINTransaction.transacted_at, func.nullif(SimpleFINTransaction.posted, 0)
    )

    sft_date = cast(func.to_timestamp(column_date), Date)

    DAY_RANGE = 5
    stmt = (
        select(
            SimpleFINTransaction,
            Transaction,
            unlinked_completed_stmt.label("is_completed"),
        )
        .where(
            and_(
                ~linked_completed_stmt,
                SimpleFINTransaction.user_id.in_(shared_user_ids),
            )
        )
        .join(
            Transaction,
            and_(
                Transaction.date.between(
                    sft_date - timedelta(days=DAY_RANGE),
                    sft_date + timedelta(days=DAY_RANGE),
                ),
                Transaction.amount == cast(SimpleFINTransaction.amount, FLOAT),
                Transaction.paycheck_id.is_(None),
                Transaction.user_id.in_(shared_user_ids),
                ~linked_transaction_stmt,
            ),
            isouter=True,
        )
        # (3) Within each SFT, closest-dated candidate first so greedy claims it
        .order_by(
            column_date,
            SimpleFINTransaction.id,
            func.abs(Transaction.date - sft_date),
            Transaction.date,
            Transaction.id,
        )
    )

    return db.session.execute(stmt).unique().all()


def find_transactions_v2():
    shared_user_ids = [u.id for u in user_queries.get_shared_users_for_all_budgets()]
    return __find_sft_candidates(shared_user_ids)


def find_transactions_for_user_v2(key, user_id):
    if key != os.environ.get("SIMPLEFIN_KEY"):
        return []

    shared_user_ids = [
        u.id for u in user_queries.get_shared_users_for_user(key=key, user_id=user_id)
    ]
    return __find_sft_candidates(shared_user_ids)


def find_transaction_for_pending_transaction(
    transaction: PendingTransaction, seen_transactions: list
) -> tuple[bool, list[tuple[Transaction | None, bool]]]:
    shared_user_ids = [u.id for u in user_queries.get_shared_users_for_all_budgets()]

    stmt = (
        select(CompletedTransaction, Transaction)
        .join(
            Transaction,
            CompletedTransaction.transaction_id == Transaction.id,
            isouter=True,
        )
        .where(
            and_(
                CompletedTransaction.simplefin_id == transaction.simplefin_id,
                CompletedTransaction.user_id.in_(shared_user_ids),
            )
        )
    )
    completed_transactions = db.session.scalars(stmt).unique().all()
    if len(completed_transactions) > 0:
        return True, [
            (t, False) if ct.transaction_id is not None else (None, False)
            for ct, t in completed_transactions
        ]

    transaction_date = transaction.date

    DAY_RANGE = 4
    start_date = transaction_date - timedelta(days=DAY_RANGE)
    end_date = transaction_date + timedelta(days=DAY_RANGE)

    stmt = (
        select(Transaction)
        .where(
            and_(
                Transaction.date.between(start_date, end_date),
                Transaction.amount == transaction.amount,
                Transaction.user_id.in_(shared_user_ids),
                Transaction.id.notin_(seen_transactions),
            )
        )
        .order_by(
            func.abs(
                extract("day", transaction_date) - extract("day", Transaction.date)
            )
        )
    )
    transactions = db.session.scalars(stmt).unique().all()

    return len(transactions) > 0, [(t, True) for t in transactions]


def get_transactions_sum(budget_id: int):
    stmt = get_transactions_query(
        selection=[func.sum(Transaction.amount)], skip_no_load=True
    ).where(Transaction.budget_id == budget_id)

    total = db.session.execute(stmt).scalar_one()

    if total is None:
        total = 0
    return total


def get_transactions_sum_query():
    stmt = get_transactions_query(
        selection=[func.sum(Transaction.amount)], skip_no_load=True
    )

    return stmt


def get_transactions_for_paycheck_id(paycheck_id, query: bool = False):
    stmt = get_transactions_query().where(Transaction.paycheck_id == paycheck_id)

    if query:
        return stmt

    return db.session.scalars(stmt).unique().all()


def get_transactions_by_category(start_date, interval=None):
    if interval == "weekly":
        interval_extract = func.extract("week", Transaction.date)
        interval_trunc = func.date_trunc("week", Transaction.date)
    else:
        interval_extract = func.extract("month", Transaction.date)
        interval_trunc = func.date_trunc("month", Transaction.date)

    stmt = (
        get_transactions_query(
            selection=[
                func.sum(Transaction.amount),
                TransactionCategory.category_id,
                interval_extract,
                interval_trunc,
            ],
            skip_no_load=True,
        )
        .join(TransactionCategory, Transaction.id == TransactionCategory.transaction_id)
        .where(Transaction.date >= start_date)
        .group_by(TransactionCategory.category_id, interval_extract, interval_trunc)
        .order_by(interval_trunc)
    )

    transactions = db.session.execute(stmt).all()

    return transactions


def __get_net_spending__(condition, year=None, month=None):
    stmt = (
        get_transactions_query(
            selection=[
                func.sum(Transaction.amount),
                Transaction.budget_id,
            ],
            skip_no_load=True,
        )
        .where(
            or_(
                Transaction.is_transfer.is_(False),
                Transaction.is_transfer.is_(None),
            )
        )
        .group_by(Transaction.budget_id)
    )

    if year:
        stmt = stmt.where(extract("year", Transaction.date) == year)
    if month:
        stmt = stmt.where(extract("month", Transaction.date) == month)

    stmt = stmt.where(condition)

    transactions = db.session.execute(stmt).all()

    return transactions


def get_net_spending_by_budget_and_category(year=None, month=None, ytd=None):
    if ytd:
        month = None

    budget_ids = {b.id for b in budget_queries.get_budgets_for_user(current_user.id)}
    spent_stmt = (
        select(Budget, Category, func.sum(Transaction.amount))
        .where(and_(Budget.id.in_(budget_ids), Transaction.amount < 0))
        .join(Transaction, Transaction.budget_id == Budget.id)
        .join(TransactionCategory, Transaction.id == TransactionCategory.transaction_id)
        .join(Category, TransactionCategory.category_id == Category.id)
        .group_by(Budget.id, Category.id)
    )

    if year:
        spent_stmt = spent_stmt.where(extract("year", Transaction.date) == year)
    if month:
        spent_stmt = spent_stmt.where(extract("month", Transaction.date) == month)

    spent_data = db.session.execute(spent_stmt).unique().all()

    income_stmt = (
        select(Budget, Category, func.sum(Transaction.amount))
        .where(and_(Budget.id.in_(budget_ids), Transaction.amount > 0))
        .join(Transaction, Transaction.budget_id == Budget.id)
        .join(TransactionCategory, Transaction.id == TransactionCategory.transaction_id)
        .join(Category, TransactionCategory.category_id == Category.id)
        .group_by(Budget.id, Category.id)
    )

    if year:
        income_stmt = income_stmt.where(extract("year", Transaction.date) == year)
    if month:
        income_stmt = income_stmt.where(extract("month", Transaction.date) == month)

    income_data = db.session.execute(income_stmt).unique().all()

    return {
        "spent": [[b.to_dict(), c.to_dict(), a] for b, c, a in spent_data],
        "income": [[b.to_dict(), c.to_dict(), a] for b, c, a in income_data],
    }


def get_net_spending_by_budget(year=None, month=None, ytd=None):
    if ytd:
        month = None

    budget_ids = {b.id for b in budget_queries.get_budgets_for_user(current_user.id)}
    spent_stmt = (
        select(Budget, func.sum(Transaction.amount))
        .where(and_(Budget.id.in_(budget_ids), Transaction.amount < 0))
        .join(Transaction, Transaction.budget_id == Budget.id)
        .group_by(Budget.id)
    )

    if year:
        spent_stmt = spent_stmt.where(extract("year", Transaction.date) == year)
    if month:
        spent_stmt = spent_stmt.where(extract("month", Transaction.date) == month)

    spent_data = db.session.execute(spent_stmt).unique().all()

    income_stmt = (
        select(Budget, func.sum(Transaction.amount))
        .where(and_(Budget.id.in_(budget_ids), Transaction.amount > 0))
        .join(Transaction, Transaction.budget_id == Budget.id)
        .group_by(Budget.id)
    )

    if year:
        income_stmt = income_stmt.where(extract("year", Transaction.date) == year)
    if month:
        income_stmt = income_stmt.where(extract("month", Transaction.date) == month)

    income_data = db.session.execute(income_stmt).unique().all()

    return {
        "spent": [[b.to_dict(), a] for b, a in spent_data],
        "income": [[b.to_dict(), a] for b, a in income_data],
    }


def get_total_spent(year, month):
    condition = Transaction.amount < 0
    return __get_net_spending__(condition=condition, year=year, month=month)


def get_total_income(year: int, month):
    condition = Transaction.amount > 0
    return __get_net_spending__(condition=condition, year=year, month=month)


def get_paycheck_transactions():
    stmt = get_transactions_query(include_budget=True).where(
        Transaction.paycheck_id.isnot(None)
    )
    return db.session.scalars(stmt).unique().all()


def get_spending_for_budget(budget_id, days):
    start_date = date.today() - timedelta(days=days)

    spending_stmt = select(
        func.coalesce(func.sum(Transaction.amount), 0), func.count()
    ).where(
        Transaction.amount < 0,
        Transaction.budget_id == budget_id,
        Transaction.date > start_date,
    )

    income_stmt = select(
        func.coalesce(func.sum(Transaction.amount), 0), func.count()
    ).where(
        Transaction.amount > 0,
        Transaction.budget_id == budget_id,
        Transaction.date > start_date,
    )

    spent, spent_count = db.session.execute(spending_stmt.limit(1)).first()
    income, income_count = db.session.execute(income_stmt.limit(1)).first()

    return {
        "spend": round(spent, 2),
        "income": round(income, 2),
        "spend_count": spent_count,
        "income_count": income_count,
    }
