"""Signup, login, and logout routes."""

from __future__ import annotations

import re

from flask import flash, g, redirect, render_template, request, session, url_for
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.extensions import db
from app.models import City, User, UserRole

from . import bp


EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
DEMO_ACCOUNTS = (
    {
        "label": "City official",
        "role": "official",
        "email": "official@happywater.demo",
        "password": "demo123",
    },
    {
        "label": "Citizen",
        "role": "citizen",
        "email": "citizen@happywater.demo",
        "password": "demo123",
    },
)


def _dashboard_for(user: User) -> str:
    if user.role == UserRole.OFFICIAL:
        return url_for("official.dashboard")
    return url_for("citizen.dashboard")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(_dashboard_for(g.user))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        error = None

        if not email or not password:
            error = "Enter both your email address and password."
        else:
            user = db.session.execute(
                select(User).where(User.email == email)
            ).scalar_one_or_none()
            if user is None or not user.check_password(password):
                error = "The email or password you entered is incorrect."

        if error is None:
            session.clear()
            session["user_id"] = user.id
            session.permanent = True
            flash(f"Welcome back, {user.name}.", "success")
            return redirect(_dashboard_for(user))
        flash(error, "error")

    selected_demo = (
        request.args.get("demo") or request.args.get("role") or ""
    ).strip().lower()
    return render_template(
        "auth/login.html",
        demo_accounts=DEMO_ACCOUNTS,
        selected_demo=selected_demo,
    )


@bp.route("/signup", methods=["GET", "POST"])
def signup():
    if g.user is not None:
        return redirect(_dashboard_for(g.user))

    cities = db.session.execute(select(City).order_by(City.name)).scalars().all()
    if request.method == "POST":
        name = " ".join(request.form.get("name", "").split())
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        password_confirm = (
            request.form.get("password_confirm")
            or request.form.get("confirm_password")
            or ""
        )
        city_raw = request.form.get("city_id", "").strip()
        errors = []

        if len(name) < 2 or len(name) > 120:
            errors.append("Name must be between 2 and 120 characters.")
        if len(email) > 255 or not EMAIL_PATTERN.fullmatch(email):
            errors.append("Enter a valid email address.")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters.")
        if password != password_confirm:
            errors.append("Password confirmation does not match.")

        city = None
        if city_raw:
            try:
                city = db.session.get(City, int(city_raw))
            except (TypeError, ValueError):
                city = None
        elif cities:
            city = cities[0]
        if city is None:
            errors.append("Select a valid community.")

        duplicate = db.session.execute(
            select(User.id).where(User.email == email)
        ).scalar_one_or_none()
        if duplicate is not None:
            errors.append("An account already exists for that email address.")

        if not errors:
            user = User(name=name, email=email, role=UserRole.CITIZEN, city=city)
            user.set_password(password)
            db.session.add(user)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                flash("An account already exists for that email address.", "error")
            except SQLAlchemyError:
                db.session.rollback()
                flash("We could not create the account. Please try again.", "error")
            else:
                session.clear()
                session["user_id"] = user.id
                session.permanent = True
                flash("Your HappyWater account is ready.", "success")
                return redirect(url_for("citizen.dashboard"))
        else:
            for error in errors:
                flash(error, "error")

    return render_template("auth/signup.html", cities=cities)


@bp.post("/logout")
def logout():
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("main.index"))
