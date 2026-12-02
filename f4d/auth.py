# Auto-split from the original monolithic main.py. See git history.
import streamlit as st
from sqlalchemy.orm import Session
from sqlalchemy.exc import NoResultFound
from connection import create_session
from sqlalchemy import and_
from model import (
    TrustFund, User,
)
from f4d.config import (
    auth_dev_user, super_admin_username, super_admin_password,
)
from f4d.context import _TF_ALIASES, reset_session_state
from f4d import telemetry
from f4d.passwords import hash_password, spend_equal_time, verify_password


def store_password_hash(session, user, password):
    """Replace a legacy plain-text (or weaker) stored password with a hash.

    Runs only after a successful check. If it fails the login still goes
    ahead; the upgrade is simply retried next time.
    """
    try:
        user.password = hash_password(password)
        session.commit()
        telemetry.event("password_upgraded", user_id=user.id)
    except Exception:  # noqa: BLE001 - never block a valid login over this
        session.rollback()
        telemetry.log.exception("password upgrade failed")


def display_login_form():
    st.subheader("Login")
    username = st.text_input("Username")
    password = st.text_input("Password", type="password")

    if st.button("Login"):
        authenticate_user(username, password)


def authenticate_user(username, password):
    with create_session() as session:
        if check_credentials(session, username, password):
            # Get user details only for non-admin login
            if username != super_admin_username:
                user = session.query(User).filter_by(username=username).first()
            else:
                user = None

            # Drop anything left over from a previous login in this browser
            # tab before installing the new user's context, so a TTL who
            # reports for several grants never sees the previous grant's
            # answers pre-filled in the next one.
            reset_session_state(keep=frozenset())

            # Update session state on successful login
            st.session_state.logged_in = True
            st.session_state.user_id = user.id if user else None
            telemetry.event("login_succeeded", user_id=user.id if user else "super_admin")
            st.success("Logged in successfully!")
            st.session_state.current_trustfund_id = None
            st.session_state.current_fiscal_year_id = None
            st.rerun()
        else:
            telemetry.event("login_failed")
            st.error("Invalid username or password.")


def check_credentials(session: Session, username: str, password: str) -> bool:
    try:
        # Check if the user table is empty
        user_count = session.query(User).count()

        # If the user table is empty, allow login with "super_admin_username and super_admin_password"
        if user_count == 0:
            return username == super_admin_username and password == super_admin_password

        # Query the user by username
        user = session.query(User).filter_by(username=username).one()
        # A dropped grant's login stays in the table (soft delete) but must
        # no longer get in.
        if user.deleted:
            spend_equal_time(password)
            return False
        ok, needs_rehash = verify_password(user.password, password)
        if needs_rehash:
            store_password_hash(session, user, password)
        return ok

    except NoResultFound:
        spend_equal_time(password)
        return False
    except Exception as e:
        print(f"An error occurred: {e}")
        # To the user this looks like a wrong password; usually it means the
        # database is unreachable, so make sure someone can see it.
        telemetry.log.exception("login check failed")
        return False


# --- Entra ID single sign-on (auth_mode=entra) ------------------------------

# App Service Authentication signs the person in with Entra ID before a
# request reaches the app, and adds this header carrying their address. It
# also strips any copy of the header a browser sends, so the value can be
# trusted -- provided the app is only reachable through App Service.
_PRINCIPAL_HEADER = "X-MS-CLIENT-PRINCIPAL-NAME"


def signed_in_user():
    """The Entra ID address of the person using the app, or None."""
    try:
        name = st.context.headers.get(_PRINCIPAL_HEADER)
    except Exception:  # noqa: BLE001 - no request context (tests, scripts)
        name = None
    return (name or auth_dev_user or "").strip() or None


def _project_choices(session):
    """[(user_id, label)] for every active project, sorted by label.

    A project is a trust fund plus the login row of the same name that the
    rest of the app keys on. The duplicate-number alias logins are left out;
    their primary fund is listed instead.
    """
    rows = (
        session.query(User.id, TrustFund.name, TrustFund.grant, TrustFund.ttl)
        .join(TrustFund, and_(TrustFund.name == User.username,
                              TrustFund.team_id == User.team_id))
        .filter(User.deleted.isnot(True), TrustFund.deleted.isnot(True))
        .all()
    )
    choices = []
    for user_id, name, grant, ttl in rows:
        if name in _TF_ALIASES:
            continue
        # Logins are named "<TF number>_admin"; show the number alone.
        number = name[:-len("_admin")] if name.endswith("_admin") else name
        label = number
        if grant and grant != number:
            label += f" — {grant}"
        if ttl:
            label += f" ({ttl})"
        choices.append((user_id, label))
    return sorted(choices, key=lambda c: c[1].lower())


def open_project(user_id):
    """Enter one project's report, with nothing left over from another."""
    reset_session_state(keep=frozenset())
    st.session_state.logged_in = True
    st.session_state.user_id = user_id
    st.session_state.current_trustfund_id = None
    st.session_state.current_fiscal_year_id = None
    telemetry.event("project_opened", user_id=user_id)


def display_project_picker(require_sign_in=False):
    """The front page: choose a project and go.

    With require_sign_in (auth_mode=entra) nothing is shown to anyone who did
    not arrive through App Service Authentication.
    """
    if require_sign_in and not signed_in_user():
        # Fail closed: without the header the app is being reached around
        # App Service Authentication, or it is switched off.
        telemetry.log.error("auth_mode=entra but no signed-in user header")
        st.error("You are not signed in. Please reload the page, or contact "
                 "F4DUmbrella@worldbank.org if this continues.")
        return

    st.success("# F4D Results Reporting")
    try:
        with create_session() as session:
            choices = _project_choices(session)
    except Exception:  # noqa: BLE001
        telemetry.log.exception("project list failed")
        st.error("The project list could not be loaded. Please try again shortly.")
        return
    if not choices:
        st.info("No projects are set up yet.")
        return

    labels = dict(choices)
    picked = st.selectbox(
        "Select your project",
        list(labels),
        index=None,
        format_func=labels.get,
        placeholder="Type a trust fund number, grant name or TTL…",
    )
    if picked is not None:
        open_project(picked)
        st.rerun()

