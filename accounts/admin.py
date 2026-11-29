from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "first_name", "last_name", "role", "is_approved", "is_staff")
    list_filter = BaseUserAdmin.list_filter + ("role", "is_approved")
    fieldsets = BaseUserAdmin.fieldsets + (
        ("Role and approval", {"fields": ("role", "is_approved")}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ("Role and approval", {"fields": ("role", "is_approved")}),
    )
