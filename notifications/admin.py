from django.contrib import admin

from .models import AppRelease, CustomerPresence, InboxNotice, NoticeRead, PushDevice

admin.site.register(CustomerPresence)


@admin.register(PushDevice)
class PushDeviceAdmin(admin.ModelAdmin):
    list_display = ('user', 'platform', 'updated_at')
    search_fields = ('user__username', 'user__first_name', 'user__last_name')
admin.site.register(InboxNotice)
admin.site.register(NoticeRead)


@admin.register(AppRelease)
class AppReleaseAdmin(admin.ModelAdmin):
    list_display = ('version_name', 'build_number', 'title', 'created_at')
    ordering = ('-build_number',)
