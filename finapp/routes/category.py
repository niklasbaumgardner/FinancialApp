from flask import Blueprint, request
from flask_login import login_required

from finapp.queries import category_queries
from finapp.utils.Sqids import sqids

category_bp = Blueprint("category_bp", __name__)


@category_bp.post("/create_category")
@login_required
def create_category():
    name = request.form.get("name")
    color = request.form.get("color")

    category_queries.create_category(name=name, color=color)
    categories = category_queries.get_categories()

    return {"success": True, "categories": [c.to_dict() for c in categories]}


@category_bp.get("/get_categories")
@login_required
def get_categories():
    categories = [c.to_dict() for c in category_queries.get_categories()]

    active = [c for c in categories if c["is_active"]]
    inactive = [c for c in categories if not c["is_active"]]

    return {"categories": categories, "active": active, "inactive": inactive}


@category_bp.post("/update_category/<string:sqid>")
@login_required
def update_category(sqid):
    category_id = sqids.decode_one(sqid)
    new_name = request.form.get("name", "")
    active = request.form.get("active", "") == "on"
    duplicate = category_queries.get_duplicate_category_by_name(new_name)
    if not duplicate or duplicate.id == category_id:
        category_queries.update_category(
            category_id=category_id, name=new_name, is_active=active
        )

    return {"ok": True}
