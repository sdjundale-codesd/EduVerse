from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect


def role_required(role, redirect_url, error_message):
    def decorator(view_func):
        @wraps(view_func)
        @login_required(login_url='login')
        def wrapped(request, *args, **kwargs):
            if request.user.role != role:
                messages.error(request, error_message)
                return redirect(redirect_url)
            return view_func(request, *args, **kwargs)

        return wrapped

    return decorator


teacher_required = role_required(
    'teacher',
    'student_dashboard',
    'Access Denied. Teachers only.',
)
student_required = role_required(
    'student',
    'teacher_dashboard',
    'Access Denied. Students only.',
)
