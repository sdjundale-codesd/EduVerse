from django.urls import path

from . import views


urlpatterns = [
    path('exams/', views.exam_hub, name='exam_hub'),
    path('exams/<int:exam_id>/take/', views.take_exam, name='take_exam'),
    path('api/exams/', views.exam_list_api, name='student_exam_list_api'),
    path('api/exams/<int:exam_id>/start/', views.start_exam_api, name='start_exam_api'),
    path('api/attempts/<int:attempt_id>/save/', views.save_attempt_api, name='save_attempt_api'),
    path('api/attempts/<int:attempt_id>/submit/', views.submit_attempt_api, name='submit_attempt_api'),
    path('api/attempts/<int:attempt_id>/result/', views.attempt_result_api, name='attempt_result_api'),
]
