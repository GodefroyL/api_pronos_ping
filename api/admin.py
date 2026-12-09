from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from api.models import Utilisateur


@admin.register(Utilisateur)
class UtilisateurAdmin(UserAdmin):
    ordering = ("pseudo",)
    list_display = ("pseudo", "mail", "pays", "is_staff")
    search_fields = ("pseudo", "mail")
    fieldsets = (
        (None, {"fields": ("pseudo", "password")}),
        ("Informations", {"fields": ("mail", "pays", "points_victoire", "points_score", "pronos", "membre_ligue")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login",)}),
    )
    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": ("pseudo", "mail", "pays", "password1", "password2"),
        }),
    )
