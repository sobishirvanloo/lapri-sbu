"""
The three separate administration sites.

None of them is the default ``admin.site``: that one is never registered in
``config.urls``, so ``/admin/`` does not exist at all.

Access rule for every site:
    active + is_staff AND (is_superuser OR member of the site's group)
"""
from django.contrib.admin import AdminSite


class RoleAdminSite(AdminSite):
    required_group = ""
    required_roles = ()
    area = "system"

    site_header = ""
    site_title = ""
    index_title = ""

    def has_permission(self, request):
        user = getattr(request, "user", None)
        if user is None or not user.is_active or not user.is_staff:
            return False
        if user.is_superuser:
            return True
        if not self.required_group:
            return False
        if self.required_roles and user.role not in self.required_roles:
            return False
        return user.groups.filter(name=self.required_group).exists()


class ReviewerAdminSite(RoleAdminSite):
    required_group = "reviewer_admins"
    required_roles = ("reviewer_admin",)
    area = "reviewer"
    site_header = "مدیریت داوری"
    site_title = "مدیریت داوری"
    index_title = "مدیریت داوری"


class StudentAdminSite(RoleAdminSite):
    required_group = "student_admins"
    required_roles = ("student_admin",)
    area = "student"
    site_header = "مدیریت دانشجویان"
    site_title = "مدیریت دانشجویان"
    index_title = "مدیریت دانشجویان"


class CreatorAdminSite(RoleAdminSite):
    required_group = "creator_admins"
    required_roles = ("creator_admin",)
    area = "creator"
    site_header = "مدیریت محتوای سایت"
    site_title = "مدیریت محتوای سایت"
    index_title = "مدیریت محتوای سایت"


reviewer_admin_site = ReviewerAdminSite(name="reviewer_admin")
student_admin_site = StudentAdminSite(name="student_admin")
creator_admin_site = CreatorAdminSite(name="creator_admin")
