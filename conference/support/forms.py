"""Forms for the support ticketing page and the support-agent portal."""
from django import forms

from accounts.forms import AreaAuthenticationForm
from accounts.models import User
from support.models import Ticket
from support.services import MAX_TICKET_LENGTH, MAX_TICKET_SUBJECT, clean_plain_text


class TicketForm(forms.Form):
    category = forms.ChoiceField(label="دسته‌بندی درخواست", choices=Ticket.Category.choices)
    subject = forms.CharField(
        label="موضوع",
        max_length=MAX_TICKET_SUBJECT,
        widget=forms.TextInput(attrs={"autocomplete": "off"}),
    )
    message = forms.CharField(
        label="شرح درخواست",
        max_length=MAX_TICKET_LENGTH,
        widget=forms.Textarea(attrs={"rows": 5}),
    )

    def clean_subject(self):
        return clean_plain_text(self.cleaned_data["subject"], max_length=MAX_TICKET_SUBJECT)

    def clean_message(self):
        return clean_plain_text(self.cleaned_data["message"], max_length=MAX_TICKET_LENGTH)


class SupportLoginForm(AreaAuthenticationForm):
    allowed_roles = (User.Roles.SUPPORT_AGENT,)
