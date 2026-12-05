from django import forms
from django.utils import timezone

from .models import Exam
from .smart_generation import (
    MAX_GENERATED_QUESTIONS,
    MAX_TEXT_LENGTH,
    MAX_UPLOAD_BYTES,
)


class ExamForm(forms.ModelForm):
    scheduled_start = forms.DateTimeField(
        required=False,
        input_formats=('%Y-%m-%dT%H:%M',),
        widget=forms.DateTimeInput(
            format='%Y-%m-%dT%H:%M',
            attrs={'class': 'form-control', 'type': 'datetime-local'},
        ),
    )
    max_attempts = forms.IntegerField(
        min_value=1,
        required=False,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'min': '1',
            'placeholder': '2',
        }),
    )
    duration = forms.IntegerField(
        min_value=1,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'min': '1',
            'placeholder': '60',
        }),
    )

    class Meta:
        model = Exam
        fields = (
            'title',
            'subject',
            'target_class',
            'exam_type',
            'delivery_mode',
            'scheduled_start',
            'max_attempts',
            'total_marks',
            'passing_marks',
            'instructions',
        )
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'form-control',
                'maxlength': '200',
                'placeholder': 'e.g. Python Mid-Term',
            }),
            'subject': forms.TextInput(attrs={
                'class': 'form-control',
                'maxlength': '100',
                'placeholder': 'e.g. Computer Science',
            }),
            'target_class': forms.TextInput(attrs={
                'class': 'form-control',
                'maxlength': '100',
                'placeholder': 'e.g. BCA Year 3',
            }),
            'exam_type': forms.Select(attrs={'class': 'form-select'}),
            'delivery_mode': forms.Select(attrs={'class': 'form-select'}),
            'max_attempts': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '1',
                'placeholder': '2',
            }),
            'total_marks': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '1',
                'placeholder': '100',
            }),
            'passing_marks': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '0',
                'placeholder': '40',
            }),
            'instructions': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Share any guidelines students should know.',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields['duration'].initial = self.instance.duration_minutes
            if self.instance.scheduled_start:
                self.initial['scheduled_start'] = timezone.localtime(
                    self.instance.scheduled_start,
                )
        self.fields['total_marks'].min_value = 1
        self.fields['passing_marks'].min_value = 0

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('delivery_mode') == 'live':
            cleaned_data['max_attempts'] = 1
            if not cleaned_data.get('scheduled_start'):
                self.add_error(
                    'scheduled_start',
                    'Set a start date and time for a live timed exam.',
                )
        else:
            cleaned_data['scheduled_start'] = None
        total_marks = cleaned_data.get('total_marks')
        passing_marks = cleaned_data.get('passing_marks')
        if total_marks is not None and passing_marks is not None and passing_marks > total_marks:
            self.add_error('passing_marks', 'Passing marks cannot exceed total marks.')
        return cleaned_data

    def save(self, commit=True):
        exam = super().save(commit=False)
        exam.duration_minutes = self.cleaned_data['duration']
        if commit:
            exam.save()
        return exam


class QuestionForm(forms.Form):
    QUESTION_TYPES = (
        ('mcq', 'Multiple choice'),
        ('desc', 'Descriptive'),
    )
    OPTION_CHOICES = (
        ('A', 'Option A'),
        ('B', 'Option B'),
        ('C', 'Option C'),
        ('D', 'Option D'),
    )

    exam = forms.ModelChoiceField(
        queryset=Exam.objects.none(),
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    q_type = forms.ChoiceField(
        choices=QUESTION_TYPES,
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'questionType'}),
    )
    text = forms.CharField(
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Write a clear question...',
        }),
    )
    option_a = forms.CharField(
        max_length=200,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Option A'}),
    )
    option_b = forms.CharField(
        max_length=200,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Option B'}),
    )
    option_c = forms.CharField(
        max_length=200,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Option C'}),
    )
    option_d = forms.CharField(
        max_length=200,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Option D'}),
    )
    correct_option = forms.ChoiceField(
        required=False,
        choices=OPTION_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    marks = forms.IntegerField(
        min_value=1,
        initial=1,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': '1'}),
    )

    def __init__(self, *args, teacher, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['exam'].queryset = Exam.objects.filter(teacher=teacher).order_by('title')

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('q_type') == 'mcq':
            for field_name in ('option_a', 'option_b', 'option_c', 'option_d'):
                if not cleaned_data.get(field_name, '').strip():
                    self.add_error(field_name, 'Add text for all four answer options.')
            if not cleaned_data.get('correct_option'):
                self.add_error('correct_option', 'Choose the correct answer.')
        return cleaned_data


class SmartQuestionGenerationForm(forms.Form):
    SOURCE_TYPES = (
        ('pdf', 'PDF'),
        ('text', 'Text'),
        ('image', 'Image'),
    )

    exam = forms.ModelChoiceField(
        queryset=Exam.objects.none(),
        widget=forms.HiddenInput(),
    )
    source_type = forms.ChoiceField(
        choices=SOURCE_TYPES,
        widget=forms.Select(attrs={
            'class': 'form-select',
            'id': 'generationSourceType',
        }),
    )
    question_count = forms.IntegerField(
        required=False,
        initial=5,
        min_value=1,
        max_value=MAX_GENERATED_QUESTIONS,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'min': '1',
            'max': str(MAX_GENERATED_QUESTIONS),
        }),
    )
    source_text = forms.CharField(
        required=False,
        max_length=MAX_TEXT_LENGTH,
        widget=forms.Textarea(attrs={
            'class': 'form-control generation-placeholder-input',
            'rows': 5,
            'id': 'generationSourceText',
            'placeholder': 'Paste lesson material, notes, or source text here...',
        }),
    )
    source_file = forms.FileField(
        required=False,
        widget=forms.FileInput(attrs={
            'class': 'form-control generation-file-input',
            'id': 'generationSourceFile',
        }),
    )

    def __init__(self, *args, teacher, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['exam'].queryset = Exam.objects.filter(
            teacher=teacher,
        ).order_by('title')

    def clean_question_count(self):
        question_count = self.cleaned_data.get('question_count')
        return question_count or 5

    def clean_source_file(self):
        uploaded_file = self.cleaned_data.get('source_file')
        if uploaded_file and uploaded_file.size > MAX_UPLOAD_BYTES:
            raise forms.ValidationError('Uploaded files must be 8 MB or smaller.')
        return uploaded_file

    def clean(self):
        cleaned_data = super().clean()
        source_type = cleaned_data.get('source_type')
        source_text = cleaned_data.get('source_text', '').strip()
        source_file = cleaned_data.get('source_file')

        if source_type == 'text':
            if not source_text:
                self.add_error('source_text', 'Paste question text to continue.')
        elif source_type in ('pdf', 'image'):
            if not source_file:
                self.add_error('source_file', 'Choose a file to continue.')
            else:
                extension = source_file.name.rsplit('.', 1)[-1].lower()
                allowed_extensions = (
                    {'pdf'} if source_type == 'pdf'
                    else {'png', 'jpg', 'jpeg', 'webp'}
                )
                if extension not in allowed_extensions:
                    self.add_error(
                        'source_file',
                        'Choose a PDF file.' if source_type == 'pdf'
                        else 'Choose a supported image file.',
                    )

        return cleaned_data
