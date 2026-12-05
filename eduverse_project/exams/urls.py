from django.urls import path
from . import views

urlpatterns = [
    path('', views.exam_list, name='exam_list'),
    path('create-exam/', views.create_exam, name='create_exam'),
    path('manage-questions/', views.manage_questions, name='manage_questions'),
    path('student-results/', views.student_results, name='student_results'),
    path('<int:exam_id>/preview/', views.exam_preview, name='exam_preview'),
]
