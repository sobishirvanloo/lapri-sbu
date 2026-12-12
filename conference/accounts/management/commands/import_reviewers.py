"""Import reviewer accounts from CSV (username,first_name,last_name,email)."""
from accounts.management.import_users import ImportUsersCommand
from accounts.models import User


class Command(ImportUsersCommand):
    help = "Imports reviewer accounts from CSV; no passwords are set."
    role = User.Roles.REVIEWER
