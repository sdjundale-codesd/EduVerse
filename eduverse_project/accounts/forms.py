from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    UserCreationForm,
)
from .models import CustomeUser


class ProfilePasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name in ('old_password', 'new_password1', 'new_password2'):
            self.fields[field_name].widget.attrs.update({
                'class': 'form-control settings-input',
                'autocomplete': (
                    'current-password' if field_name == 'old_password'
                    else 'new-password'
                ),
            })


class ProfileSettingsForm(forms.ModelForm):
    teaching_classes = forms.CharField(
        required=False,
        label='Classes / years you teach',
        help_text='Enter multiple classes separated by commas or new lines.',
        widget=forms.Textarea(attrs={
            'class': 'form-control settings-input',
            'rows': 3,
            'placeholder': 'FYBCA, SYBCA, TYBCA',
        }),
    )
    teaching_subjects = forms.CharField(
        required=False,
        label='Subjects you teach',
        help_text='Enter multiple subjects separated by commas or new lines.',
        widget=forms.Textarea(attrs={
            'class': 'form-control settings-input',
            'rows': 3,
            'placeholder': 'Python, Database Management',
        }),
    )

    class Meta:
        model = CustomeUser
        fields = [
            'first_name', 'last_name', 'email', 'phone_number', 'college',
            'student_class', 'student_division', 'teaching_classes', 'teaching_subjects',
        ]
        widgets = {
            'first_name': forms.TextInput(attrs={
                'class': 'form-control settings-input',
                'autocomplete': 'given-name',
            }),
            'last_name': forms.TextInput(attrs={
                'class': 'form-control settings-input',
                'autocomplete': 'family-name',
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control settings-input',
                'autocomplete': 'email',
            }),
            'phone_number': forms.TelInput(attrs={
                'class': 'form-control settings-input',
                'autocomplete': 'tel',
            }),
            'college': forms.TextInput(attrs={
                'class': 'form-control settings-input',
                'placeholder': 'College / institute (optional)',
            }),
            'student_class': forms.TextInput(attrs={
                'class': 'form-control settings-input',
                'placeholder': 'e.g. SYBCA',
            }),
            'student_division': forms.TextInput(attrs={
                'class': 'form-control settings-input',
                'placeholder': 'e.g. A (optional)',
            }),
        }

    def __init__(self, *args, section='personal', **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.initial['teaching_classes'] = '\n'.join(self.instance.teaching_classes or [])
            self.initial['teaching_subjects'] = '\n'.join(self.instance.teaching_subjects or [])

        if section == 'academic':
            role_fields = (
                ('student_class', 'student_division')
                if getattr(self.instance, 'role', 'student') == 'student'
                else ('teaching_classes', 'teaching_subjects')
            )
            visible_fields = {'college', *role_fields}
        else:
            visible_fields = {'first_name', 'last_name', 'email', 'phone_number'}
        for field_name in tuple(self.fields):
            if field_name not in visible_fields:
                self.fields.pop(field_name)

    @staticmethod
    def _split_list(value):
        items = []
        for line in value.splitlines():
            items.extend(part.strip() for part in line.split(','))
        return list(dict.fromkeys(item for item in items if item))

    def save(self, commit=True):
        user = super().save(commit=False)
        if user.role == 'teacher':
            user.teaching_classes = self._split_list(self.cleaned_data.get('teaching_classes', ''))
            user.teaching_subjects = self._split_list(self.cleaned_data.get('teaching_subjects', ''))
        if commit:
            user.save()
            self.save_m2m()
        return user


class CustomeUserCreationForm(UserCreationForm):
    class Meta:
        model = CustomeUser
        fields = ['username', 'email', 'role', 'phone_number']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].help_text = ''


class UserLoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].help_text = ''


class ContactForm(forms.Form):
    name = forms.CharField(
        max_length=100,
        label='Your name',
        widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'name'}),
    )
    email = forms.EmailField(
        label='Email address',
        widget=forms.EmailInput(attrs={'class': 'form-control', 'autocomplete': 'email'}),
    )
    subject = forms.CharField(
        max_length=180,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    message = forms.CharField(
        widget=forms.Textarea(attrs={'rows': 5, 'class': 'form-control'}),
        max_length=5000,
    )
