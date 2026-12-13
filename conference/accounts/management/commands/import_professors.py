"""Import professors without granting reviewer access."""
from accounts.management.import_users import ImportUsersCommand
from accounts.models import User


class Command(ImportUsersCommand):
    help = "Import professors; optional initial_password only applies to new accounts."
    role = User.Roles.PROFESSOR
