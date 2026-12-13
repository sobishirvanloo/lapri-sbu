"""Import reviewer accounts from CSV (username,first_name,last_name,email)."""
from accounts.management.import_users import ImportUsersCommand
from accounts.models import User


class Command(ImportUsersCommand):
    help = "Import reviewers; optional initial_password only applies to new accounts."
    role = User.Roles.REVIEWER
