# Auto-split from the original monolithic main.py. See git history.
import os
from dotenv import load_dotenv

load_dotenv()

f4d_admin_username = os.getenv("f4d_admin_username")
f4d_admin_password = os.getenv("f4d_admin_password")
super_admin_username = os.getenv("super_admin_username")
super_admin_password = os.getenv("super_admin_password")

# How people get in.
#   password (default) -- the app's own username/password form.
#   entra              -- Microsoft Entra ID single sign-on, done by App Service
#                         Authentication in front of the app. The app asks for
#                         no password; it shows a project picker instead.
auth_mode = (os.getenv("auth_mode") or "password").strip().lower()
# Local development only: stands in for the signed-in address when running
# auth_mode=entra on a workstation, where there is no App Service in front.
# Never set this on a deployed app -- it would let everyone in unauthenticated.
auth_dev_user = (os.getenv("auth_dev_user") or "").strip()
