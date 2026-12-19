"""Public signup and the participant administration switches."""
from django import forms
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from accounts.models import RegistrationPolicy, User
from accounts.participants import admin_page
from accounts.phones import normalize_phone
from audit.models import AuditLog
from audit.utils import log_event


class SignupForm(UserCreationForm):
    role = forms.ChoiceField(label='نوع شرکت‌کننده')
    phone = forms.CharField(
        label='شماره تلفن', max_length=32,
        widget=forms.TextInput(attrs={'type': 'tel', 'autocomplete': 'tel', 'dir': 'ltr'}),
        help_text='شماره تلفن ایران را با صفر اول یا ‎+98 وارد کنید.',
        error_messages={'unique': 'این شماره تلفن قبلاً ثبت شده است.'},
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('role', 'first_name', 'last_name', 'phone', 'institution', 'email', 'username')

    def __init__(self, roles, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['role'].choices = [('', 'انتخاب کنید')] + [(r.value, r.label) for r in roles]
        if len(roles) == 1:
            self.initial['role'] = roles[0]
        elif self.initial.get('role') not in roles:
            self.initial['role'] = ''
        for name, field in self.fields.items():
            field.required = name not in ('email', 'institution')
            if not field.required:
                field.label = f'{field.label} (اختیاری)'
        self.fields['email'].help_text = 'برای بازیابی رمز عبور از طریق ایمیل، این قسمت را تکمیل کنید.'
        self.fields['email'].widget.attrs['dir'] = 'ltr'
        self.fields['username'].help_text = 'برای ورود می‌توانید از نام کاربری یا شماره تلفن استفاده کنید.'
        self.fields['password1'].help_text = 'حداقل ۵ نویسه؛ از رمزهای رایج یا فقط عددی استفاده نکنید.'

    def clean_username(self):
        username = super().clean_username()
        if username and normalize_phone(username):
            raise forms.ValidationError('نام کاربری نباید به شکل شماره تلفن باشد.')
        return username

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data['phone'])
        if not phone:
            raise forms.ValidationError('شماره تلفن را با کد شهر یا پیش‌شمارهٔ همراه وارد کنید.')
        return phone

    def clean_email(self):
        email = self.cleaned_data['email']
        if email and User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('این ایمیل قابل استفاده نیست. اگر حساب دارید وارد شوید.')
        return email


@sensitive_post_parameters('password1', 'password2')
@never_cache
@require_http_methods(['GET', 'POST'])
def register(request):
    area = request.GET.get('role')
    context = {'area': area if area in ('student', 'professor') else None, 'public_auth': True}
    if request.user.is_authenticated:
        if request.method == 'POST':
            raise PermissionDenied
        return render(request, 'auth/register.html', context)
    roles = RegistrationPolicy.current().open_roles()
    if area is not None:
        roles = [r for r in roles if r == area]
    if request.method == 'GET':
        form = SignupForm(roles) if roles else None
    else:
        role = request.POST.get('role')
        if role not in roles:
            return render(request, 'auth/register.html', {**context, 'closed': True}, status=403)
        form = SignupForm(roles, request.POST)
        if form.is_valid():
            # Hash before locking so other signups and policy updates need not wait for Argon2.
            user = form.save(commit=False)
            try:
                with transaction.atomic():
                    if role not in RegistrationPolicy.current(for_update=True).open_roles():
                        raise PermissionDenied
                    if user.email and User.objects.filter(email__iexact=user.email).exists():
                        form.add_error('email', 'این ایمیل قابل استفاده نیست.')
                    elif User.objects.filter(username__iexact=user.username).exists():
                        form.add_error('username', 'این نام کاربری قابل استفاده نیست.')
                    elif User.objects.filter(phone=user.phone).exists():
                        form.add_error('phone', form.fields['phone'].error_messages['unique'])
                    else:
                        user.participant_role = user.role
                        user.save(force_insert=True)
            except ValidationError as exc:
                form.add_error(None, exc)
            except IntegrityError:
                if User.objects.filter(phone=user.phone).exists():
                    form.add_error('phone', form.fields['phone'].error_messages['unique'])
                elif User.objects.filter(username__iexact=user.username).exists():
                    form.add_error('username', 'این نام کاربری قابل استفاده نیست.')
                else:
                    raise
            if not form.errors:
                login(request, user, backend='django.contrib.auth.backends.ModelBackend')
                return redirect(f'{role}:dashboard')
    if area and form is not None:
        form.fields['role'].widget = forms.HiddenInput()
    return render(request, 'auth/register.html', {**context, 'registration_form': form})


@require_http_methods(['GET', 'POST'])
@transaction.atomic
def registration_settings(request):
    # This view is mounted only through student_admin_site.admin_view.
    if not request.user.has_perm('accounts.change_user'):
        raise PermissionDenied
    policy = RegistrationPolicy.current(for_update=request.method == 'POST')
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'lock' and request.user.is_superuser:
            fields = ('locked',)
        elif action == 'sections' and not policy.locked:
            fields = ('student', 'professor')
        else:
            raise PermissionDenied
        for field in fields:
            setattr(policy, field, request.POST.get(field) == 'on')
        policy.save(update_fields=fields)
        log_event(event=AuditLog.Event.ADMIN_CHANGE, area='student', request=request,
                  user=request.user, object_repr='تنظیمات ثبت‌نام',
                  details={key: getattr(policy, key) for key in fields})
        messages.success(request, 'تنظیمات ثبت‌نام ذخیره شد.')
        return redirect('student_admin:registration')
    return admin_page(request, 'participants/registration.html', policy=policy, title='تنظیمات ثبت‌نام')
