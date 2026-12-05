from django.contrib import admin
from .models import CustomeUser

admin.site.site_header = "EduVerse Administration" 
admin.site.site_title = "EduVerse Admin"           
admin.site.index_title = "Welcome to EduVerse Portal" 

@admin.register(CustomeUser)
class CustomeUserAdmin(admin.ModelAdmin):
    list_display = ('id', 'username', 'email', 'role', 'is_active') 
    search_fields = ('username', 'email')
    list_filter = ('role', 'is_active')
    ordering = ('-id',) 
    readonly_fields = ('id',)
    fieldsets = (
        ('Login Information', { 
            'fields': ('id', 'username', 'password')
        }),
        ('User Role & Status', { 
            'fields': ('email', 'role', 'is_active') 
        }),
    )
