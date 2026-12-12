"""Review submission form (built per review, all sections in one page)."""
import re

from django import forms
from django.core.exceptions import ValidationError

from reviews.models import Criterion, Review
from reviews.services import standing_choices

PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"
ASCII_DIGITS = "0123456789"
_DIGIT_MAP = {ord(p): a for p, a in zip(PERSIAN_DIGITS, ASCII_DIGITS)}
_DIGIT_MAP.update({ord(p): a for p, a in zip(ARABIC_DIGITS, ASCII_DIGITS)})


def normalize_digits(value):
    """Accept Persian/Arabic digits and normalise them to ASCII."""
    if value is None:
        return value
    if isinstance(value, int):
        return value
    text = str(value).translate(_DIGIT_MAP)
    # Persian decimal separator / thousands separators are not valid here.
    return re.sub(r"[\s\u200c]", "", text)


class NormalizedIntegerField(forms.IntegerField):
    def to_python(self, value):
        return super().to_python(normalize_digits(value))


class ReviewSubmissionForm(forms.Form):
    """Base class; concrete fields are attached by ``build_review_form``."""

    review = None
    criteria = ()
    kind = "oral"
    is_final = False

    def __init__(self, *args, review=None, criteria=(), kind="oral", **kwargs):
        self.review = review
        self.criteria = tuple(criteria)
        self.kind = kind
        self.is_final = (kwargs.get("data") or {}).get("action") == "final"
        self.score_values = {}
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        self.score_values = {}
        for criterion in self.criteria:
            value = cleaned.get(f"score_{criterion.pk}")
            if value is None:
                if self.is_final:
                    self.add_error(
                        f"score_{criterion.pk}",
                        "برای ثبت نهایی، امتیاز همه‌ی معیارها لازم است.",
                    )
            else:
                if value < 0 or value > criterion.max_score:
                    self.add_error(
                        f"score_{criterion.pk}",
                        f"امتیاز باید بین ۰ تا {criterion.max_score} باشد.",
                    )
                else:
                    self.score_values[criterion] = value

        if self.is_final and self.kind == "oral":
            for name in ("strengths", "weaknesses"):
                if not (cleaned.get(name) or "").strip():
                    self.add_error(name, "این بخش برای ثبت نهایی الزامی است.")

        return cleaned

    def computed_totals(self):
        totals = {"speaker": 0, "publishability": 0, "total": 0}
        for criterion, value in self.score_values.items():
            if criterion.group == "speaker":
                totals["speaker"] += value
            elif criterion.group == "publishability":
                totals["publishability"] += value
            totals["total"] += value
        if self.kind != "oral":
            return {"speaker": None, "publishability": None, "total": totals["total"]}
        return totals

    def save(self):
        from django.db import transaction

        from reviews.models import Score
        from reviews.services import finalize_review

        review = self.review
        with transaction.atomic():
            for criterion in self.criteria:
                value = self.score_values.get(criterion)
                if value is None:
                    Score.objects.filter(review=review, criterion=criterion).delete()
                else:
                    Score.objects.update_or_create(
                        review=review, criterion=criterion, defaults={"value": value}
                    )

            cleaned = self.cleaned_data
            review.publishability = cleaned.get("publishability") or ""
            review.standing = cleaned.get("standing") or ""
            if self.kind == "oral":
                review.strengths = cleaned.get("strengths") or ""
                review.weaknesses = cleaned.get("weaknesses") or ""
                review.notes = cleaned.get("notes") or ""
            review.save()

            if self.is_final:
                finalize_review(review)
        return review


def build_review_form(review, data=None):
    """Create the concrete form for a review (one page per form)."""
    kind = review.assignment.paper.kind
    criteria = list(
        Criterion.objects.filter(form_kind=kind, is_active=True).order_by("order")
    )
    is_final_action = bool((data or {}).get("action") == "final")

    fields = {}
    for criterion in criteria:
        fields[f"score_{criterion.pk}"] = NormalizedIntegerField(
            required=False,
            min_value=0,
            max_value=criterion.max_score,
            label=f"{criterion.order}. {criterion.text}",
            error_messages={
                "invalid": "امتیاز باید یک عدد صحیح باشد.",
                "min_value": "امتیاز نمی‌تواند کمتر از ۰ باشد.",
                "max_value": f"امتیاز نمی‌تواند بیشتر از {criterion.max_score} باشد.",
            },
            widget=forms.NumberInput(
                attrs={
                    "min": 0,
                    "max": criterion.max_score,
                    "inputmode": "numeric",
                    "class": "score-input",
                    "data-group": criterion.group,
                    "data-max": criterion.max_score,
                }
            ),
        )

    fields["publishability"] = forms.ChoiceField(
        choices=[("", "--- انتخاب کنید ---")] + list(Review.Publishability.choices),
        required=is_final_action,
        label="قابلیت انتشار",
        widget=forms.RadioSelect(attrs={"class": "radio-list"}),
        error_messages={"required": "انتخاب قابلیت انتشار الزامی است."},
    )
    fields["standing"] = forms.ChoiceField(
        choices=[("", "--- انتخاب کنید ---")] + standing_choices(kind),
        required=is_final_action,
        label="ارزیابی نهایی",
        widget=forms.RadioSelect(attrs={"class": "radio-list"}),
        error_messages={"required": "انتخاب ارزیابی نهایی الزامی است."},
    )
    if kind == "oral":
        fields["strengths"] = forms.CharField(
            required=is_final_action,
            label="نقاط قوت اصلی ارائه و پژوهش",
            widget=forms.Textarea(attrs={"rows": 4}),
            error_messages={"required": "این بخش برای ثبت نهایی الزامی است."},
        )
        fields["weaknesses"] = forms.CharField(
            required=is_final_action,
            label="مهم‌ترین نقاط ضعف و پیشنهادهای اصلاحی",
            widget=forms.Textarea(attrs={"rows": 4}),
            error_messages={"required": "این بخش برای ثبت نهایی الزامی است."},
        )
        fields["notes"] = forms.CharField(
            required=False,
            label="توضیحات تکمیلی داور (اختیاری)",
            widget=forms.Textarea(attrs={"rows": 3}),
        )

    fields = {
        **fields,
        "__init__": ReviewSubmissionForm.__init__,
        "clean": ReviewSubmissionForm.clean,
        "save": ReviewSubmissionForm.save,
        "computed_totals": ReviewSubmissionForm.computed_totals,
    }
    form_class = type("ReviewForm", (ReviewSubmissionForm,), fields)
    return form_class(
        data=data,
        review=review,
        criteria=criteria,
        kind=kind,
    )
