"""Route aktivasi akun, login (email + password), lupa password (kode OTP), dan logout."""
from flask import Blueprint, flash, redirect, render_template, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db, limiter
from app.models import User
from app.schemas.auth_schema import ActivateAccountForm, ForgotPasswordForm, LoginForm, ResetPasswordForm
from app.services.audit_service import log_audit
from app.services.auth_service import (
    ACTIVATION_LINK_INVALID_ERROR,
    activate_account as activate_with_token,
    authenticate_user,
    get_activation,
    resend_password_reset_code,
    reset_password as reset_password_with_code,
    start_password_reset,
)
from app.utils.constants import (
    AUDIT_ACTION_LOGOUT,
    OTP_LENGTH,
    OTP_RESEND_COOLDOWN_SECONDS,
    SESSION_PASSWORD_RESET_KEY,
)
from app.utils.exceptions import AuthError
from app.utils.text_helper import mask_email

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")

@auth_bp.route("/activate/<token>", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def activate_account(token):
    """Halaman dari link aktivasi di email: bikin password (2x), abis itu login biasa."""
    activation = get_activation(token)
    if activation is None:
        flash(ACTIVATION_LINK_INVALID_ERROR, "danger")
        return redirect(url_for("auth.login"))

    form = ActivateAccountForm()
    if form.validate_on_submit():
        try:
            activate_with_token(token, form.password.data)
        except AuthError as error:
            flash(str(error), "danger")
        else:
            flash("Your account is active. Log in with your email and new password.", "success")
            return redirect(url_for("auth.login"))
    return render_template("pages/auth/activate.html", form=form, email=db.session.get(User, activation.user_id).email)

@auth_bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def login():
    """Login pake email + password."""
    if current_user.is_authenticated:
        return redirect(url_for("main.home"))

    form = LoginForm()
    if form.validate_on_submit():
        try:
            user = authenticate_user(form.email.data, form.password.data)
        except AuthError as error:
            flash(str(error), "danger")
        else:
            # ganti ke session baru yg bersih, baru login-in user
            session.clear()
            login_user(user)
            session.permanent = True
            return redirect(url_for("main.home"))

    return render_template("pages/auth/login.html", form=form)

# LUPA PASSWORD
def get_password_reset_state():
    return session.get(SESSION_PASSWORD_RESET_KEY)

def expired_password_reset():
    flash("Your password reset session expired, please request a new code", "warning")
    return redirect(url_for("auth.forgot_password"))

@auth_bp.route("/forgot", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def forgot_password():
    """Lupa password langkah 1: isi email. Layar selalu sama, terdaftar atau nggak."""
    form = ForgotPasswordForm()
    if form.validate_on_submit():
        try:
            reset_state = start_password_reset(form.email.data)
        except AuthError as error:
            flash(str(error), "danger")
        else:
            session[SESSION_PASSWORD_RESET_KEY] = reset_state
            flash("If the email is registered, a reset code has been sent", "info")
            return redirect(url_for("auth.reset_password"))
    return render_template("pages/auth/forgot.html", form=form)

@auth_bp.route("/reset", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def reset_password():
    """Lupa password langkah 2: kode dari email + password baru."""
    reset_state = get_password_reset_state()
    if reset_state is None:
        return expired_password_reset()

    form = ResetPasswordForm()
    if form.validate_on_submit():
        try:
            reset_password_with_code(reset_state, form.otp_code.data, form.password.data)
        except AuthError as error:
            flash(str(error), "danger")
            # hitungan percobaan cabang email ga terdaftar disimpen balik ke session
            session[SESSION_PASSWORD_RESET_KEY] = reset_state
        else:
            session.pop(SESSION_PASSWORD_RESET_KEY, None)
            flash("Your password has been reset. Please log in with the new password.", "success")
            return redirect(url_for("auth.login"))

    return render_template(
        "pages/auth/reset.html",
        form=form,
        masked_email=mask_email(reset_state["email"]),
        otp_length=OTP_LENGTH,
        resend_cooldown_seconds=OTP_RESEND_COOLDOWN_SECONDS,
    )

@auth_bp.post("/reset/resend")
@limiter.limit("3 per minute")
def resend_reset_code():
    """Kirim ulang kode lupa password."""
    reset_state = get_password_reset_state()
    if reset_state is None:
        return expired_password_reset()
    try:
        resend_password_reset_code(reset_state)
    except AuthError as error:
        flash(str(error), "warning")
    else:
        session[SESSION_PASSWORD_RESET_KEY] = reset_state
        flash("If the email is registered, a new reset code has been sent", "success")
    return redirect(url_for("auth.reset_password"))

@auth_bp.post("/logout")
@login_required
def logout():
    """Logout. Sengaja POST biar ga bisa dipicu lewat link/gambar dari luar."""
    log_audit(AUDIT_ACTION_LOGOUT, "users", entity_id=current_user.id, user=current_user)
    db.session.execute(
        db.update(User).where(User.id == current_user.id)
        .values(session_version=User.session_version + 1)
    )
    db.session.commit()
    logout_user()
    session.clear()
    flash("You have logged out", "info")
    return redirect(url_for("auth.login"))
