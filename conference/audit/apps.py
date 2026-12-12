from django.apps import AppConfig


class AuditConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "audit"
    verbose_name = "گزارش رویدادها"

    def ready(self):
        from audit import signals  # noqa: F401

        signals.connect_axes_signals()
