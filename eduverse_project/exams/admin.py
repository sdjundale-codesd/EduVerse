from django.contrib import admin
from .models import Exam, Question, Option

@admin.register(Exam)
class ExamAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'title',
        'subject',
        'target_class',
        'teacher',
        'is_published',
        'delivery_mode',
        'scheduled_start',
        'max_attempts',
        'total_marks',
        'passing_marks',
        'duration_minutes',
        'created_at',
    )
    search_fields = ('title', 'subject', 'target_class')
    list_filter = ('teacher', 'is_published', 'exam_type', 'delivery_mode', 'created_at')
    ordering = ('-id',)

admin.site.register(Question)
admin.site.register(Option)