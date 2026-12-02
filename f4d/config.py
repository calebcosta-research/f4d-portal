# Auto-split from the original monolithic main.py. See git history.
import os
from dotenv import load_dotenv

load_dotenv()

f4d_admin_username = os.getenv("f4d_admin_username")
f4d_admin_password = os.getenv("f4d_admin_password")
super_admin_username = os.getenv("super_admin_username")
super_admin_password = os.getenv("super_admin_password")

# How people get in.
#   picker (default) -- no login in the app: the front page is a project
#                       picker. Sign-in is whatever stands in front of the app
#                       (App Service Authentication with Entra ID, and the WB
#                       network); the app itself does not check for it.
#   entra            -- the same picker, but the app also refuses anyone who
#                       does not arrive signed in through App Service
#                       Authentication.
#   password         -- the app's own username/password form.
auth_mode = (os.getenv("auth_mode") or "picker").strip().lower()
# Local development only: stands in for the signed-in address when running
# auth_mode=entra on a workstation, where there is no App Service in front.
# Never set this on a deployed app -- it would let everyone in unauthenticated.
auth_dev_user = (os.getenv("auth_dev_user") or "").strip()
