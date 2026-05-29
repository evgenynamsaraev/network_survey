from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ('username', 'email', 'uuid', 'is_staff')
    search_fields = ('username', 'email', 'uuid')
    readonly_fields = ('uuid',)

    fieldsets = UserAdmin.fieldsets + (
        ('Дополнительно', {'fields': ('uuid',)}),
    )