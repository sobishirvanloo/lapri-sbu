"""Support ticket & chat log administration (role-routed)."""
from django.contrib import admin, messages

from admin_sites import student_admin_site
from audit.admin_mixins import AuditAdminMixin, CsvExportMixin
from audit.models import AuditLog
from audit.utils import log_event
from support.models import ChatMessage, ChatRoom, Ticket, TicketReply
from support.services import ban_user_from_support


class TicketReplyInline(admin.TabularInline):
    model = TicketReply
    extra = 1
    fields = ("author_name", "is_staff_reply", "body", "created_at")
    readonly_fields = ("author_name", "is_staff_reply", "created_at")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Ticket, site=student_admin_site)
class TicketAdmin(AuditAdminMixin, CsvExportMixin, admin.ModelAdmin):
    list_display = ("id", "subject", "category", "status", "user_display", "created_at")
    list_filter = ("category", "status", "created_at")
    search_fields = ("subject", "message", "user__username", "user__first_name", "user__last_name")
    readonly_fields = ("user", "category", "subject", "message", "ip_address", "created_at", "updated_at")
    fields = ("user", "category", "status", "subject", "message", "ip_address", "created_at", "updated_at")
    inlines = (TicketReplyInline,)
    actions = ("export_csv", "export_pdf", "ban_ticket_users")
    csv_filename = "support-tickets.csv"
    pdf_title = "تیکت‌های پشتیبانی"

    @admin.display(description="کاربر")
    def user_display(self, obj):
        return f"{obj.user.display_name} ({obj.user.username})"

    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related("user")
        if request.user.is_superuser:
            return qs
        # Technical/bug tickets are exclusively routed to superadmin.
        return qs.filter(category=Ticket.Category.EXECUTIVE)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    def save_formset(self, request, form, formset, change):
        instances = formset.save(commit=False)
        for reply in instances:
            if not reply.pk:
                reply.author = request.user
                reply.author_name = request.user.display_name
                reply.is_staff_reply = True
            reply.save()
            log_event(
                event=AuditLog.Event.SUPPORT_TICKET,
                area=AuditLog.Area.SUPPORT,
                user=request.user,
                request=request,
                object_repr=f"ticket #{reply.ticket_id} reply",
                details={"ticket_id": reply.ticket_id, "category": reply.ticket.category},
            )
        formset.save_m2m()

    @admin.action(description="مسدود کردن کاربر تیکت از چت و تیکت")
    def ban_ticket_users(self, request, queryset):
        count = 0
        seen = set()
        for ticket in queryset.select_related("user"):
            if ticket.user_id not in seen and not ticket.user.is_superuser:
                seen.add(ticket.user_id)
                ban_user_from_support(ticket.user, actor=request.user, request=request)
                count += 1
        self.message_user(request, f"{count} کاربر از پشتیبانی و چت مسدود شد.", messages.WARNING)


@admin.register(ChatRoom, site=student_admin_site)
class ChatRoomAdmin(admin.ModelAdmin):
    list_display = ("id", "user_display", "agent_display", "status", "created_at", "updated_at")
    list_filter = ("status",)
    readonly_fields = ("user", "agent", "status", "created_at", "updated_at")

    @admin.display(description="کاربر")
    def user_display(self, obj):
        return f"{obj.user.display_name} ({obj.user.username})"

    @admin.display(description="ادمین پاسخگو")
    def agent_display(self, obj):
        return obj.agent.display_name if obj.agent else "—"

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ChatMessage, site=student_admin_site)
class ChatMessageAdmin(CsvExportMixin, admin.ModelAdmin):
    list_display = ("id", "room", "sender_name", "sender_username", "is_agent", "body", "created_at")
    list_filter = ("is_agent", "created_at")
    search_fields = ("sender_name", "sender_username", "body")
    readonly_fields = ("room", "sender", "sender_name", "sender_username", "is_agent", "body", "sender_ip", "created_at")
    actions = ("export_csv", "export_pdf")
    csv_filename = "chat-logs.csv"
    pdf_title = "گزارش پیام‌های چت آنلاین"

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
