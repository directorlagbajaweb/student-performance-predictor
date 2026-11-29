from django.urls import path

from . import admin_views, views

urlpatterns = [
    path("dashboard/", views.dashboard, name="dashboard"),
    path("dashboard/student/", views.student_dashboard, name="student_dashboard"),
    path(
        "dashboard/student/update/",
        views.update_student_details,
        name="update_student_details",
    ),
    path("dashboard/lecturer/", views.lecturer_dashboard, name="lecturer_dashboard"),
    path(
        "dashboard/lecturer/students/<int:pk>/",
        views.lecturer_student_detail,
        name="lecturer_student_detail",
    ),
    path("dashboard/admin/", admin_views.admin_dashboard, name="admin_dashboard"),
    path("dashboard/admin/users/", admin_views.user_management, name="user_management"),
    path(
        "dashboard/admin/users/<int:pk>/approve/",
        admin_views.approve_lecturer,
        name="approve_lecturer",
    ),
    path(
        "dashboard/admin/users/<int:pk>/reject/",
        admin_views.reject_lecturer,
        name="reject_lecturer",
    ),
    path(
        "dashboard/admin/users/<int:pk>/toggle-active/",
        admin_views.toggle_user_active,
        name="toggle_user_active",
    ),
    path("dashboard/admin/model/", admin_views.model_management, name="model_management"),
    path("dashboard/admin/model/retrain/", admin_views.retrain_model, name="retrain_model"),
    path(
        "dashboard/admin/model/datasets/<int:pk>/toggle/",
        admin_views.toggle_dataset,
        name="toggle_dataset",
    ),
    path(
        "dashboard/admin/model/datasets/<int:pk>/delete/",
        admin_views.delete_dataset,
        name="delete_dataset",
    ),
    path(
        "dashboard/admin/model/runs/<int:pk>/activate/",
        admin_views.activate_training_run,
        name="activate_training_run",
    ),
]
