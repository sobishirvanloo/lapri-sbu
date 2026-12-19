"""Reusable server-side access control for every protected view."""
from django.contrib.auth.mixins import AccessMixin
from django.core.exceptions import PermissionDenied


class RoleRequiredMixin(AccessMixin):
    """Authentication + role check, enforced before the view runs.

    - unauthenticated -> redirect to ``login_url`` (the area's login page)
    - authenticated but wrong role -> 403 (never reveal that the page exists)
    - superusers are allowed only when ``allow_superuser`` is True
    """

    allowed_roles = ()
    allow_superuser = False
    raise_exception = True

    def user_has_access(self, user):
        if not user.is_authenticated or not user.is_active:
            return False
        if user.is_superuser and self.allow_superuser:
            return True
        return user.has_any_role(self.allowed_roles)

    def handle_no_permission(self):
        # Unauthenticated users were already redirected by dispatch().
        raise PermissionDenied("دسترسی به این بخش مجاز نیست.")

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission_redirect(request)
        if not self.user_has_access(request.user):
            raise PermissionDenied("دسترسی به این بخش مجاز نیست.")
        return super().dispatch(request, *args, **kwargs)

    def handle_no_permission_redirect(self, request):
        from django.contrib.auth.views import redirect_to_login

        return redirect_to_login(
            request.get_full_path(),
            self.get_login_url(),
            self.get_redirect_field_name(),
        )
