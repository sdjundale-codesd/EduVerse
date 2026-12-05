from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('accounts.urls')),      # Accounts च्या लिंक्ससाठी
    path('exams/', include('exams.urls')),   # Teacher exam authoring and results
    path('testing/', include('testing.urls')),
]