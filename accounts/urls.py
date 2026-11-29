from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

urlpatterns = [
    path("signup/student/", views.student_signup, name="student_signup"),
    path("signup/lecturer/", views.lecturer_signup, name="lecturer_signup"),
    path("get-started/", views.get_started, name="get_started"),
    path("get-started/student/", views.get_started_student, name="get_started_student"),
    path("get-started/lecturer/", views.get_started_lecturer, name="get_started_lecturer"),
    path("tour/complete/", views.complete_tour, name="complete_tour"),
    path("login/", views.UserLoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
]
