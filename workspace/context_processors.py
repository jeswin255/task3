from .models import Notification


def workspace_context(request):
    if not request.user.is_authenticated:
        return {}
    return {
        "unread_notification_count": Notification.objects.filter(
            recipient=request.user, project__memberships__user=request.user, is_read=False
        ).count()
    }
