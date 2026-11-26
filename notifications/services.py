import logging
import os
import threading

from django.conf import settings
from django.db import close_old_connections, transaction

logger = logging.getLogger(__name__)

_READY = False
_UNAVAILABLE = False


def send_later(topics, title, body, data=None):
    """Queue the send until the database transaction has committed."""
    payload = dict(data or {})
    audience = []
    for topic in list(topics) + ['admins']:
        if topic not in audience:
            audience.append(topic)

    def _run():
        threading.Thread(
            target=send_to_topics,
            args=(audience, title, body, payload),
            daemon=True,
        ).start()

    transaction.on_commit(_run)


def send_to_topics(topics, title, body, data=None):
    """Send one notification to each topic. A missing key never breaks the shop."""
    try:
        try:
            _remember(topics, title, body, data)
        except Exception:
            logger.exception('Could not store notification')

        messaging = _messaging()
        if messaging is None:
            return False

        payload = {key: str(value) for key, value in (data or {}).items()}
        image = payload.get('image') or None
        messages = [
            messaging.Message(
                topic=topic,
                notification=_push_notification(title, body, image),
                data=payload,
                android=_android_config(image),
                apns=_apns_config(image),
            )
            for topic in topics
        ]
        messaging.send_each(messages)
        return True
    except Exception:
        logger.exception('Could not send notification to %s', topics)
        return False
    finally:
        close_old_connections()


def notify_user_later(user_id, title, body, data=None):
    """Tell one customer after the current database transaction commits."""
    if not user_id:
        return
    payload = dict(data or {})

    def _run():
        threading.Thread(
            target=send_to_user,
            args=(user_id, title, body, payload),
            daemon=True,
        ).start()

    transaction.on_commit(_run)


def send_to_user(user_id, title, body, data=None):
    """Store a private inbox row, then push it to this customer's phones."""
    try:
        try:
            _remember_user(user_id, title, body, data)
        except Exception:
            logger.exception('Could not store a personal notification')

        messaging = _messaging()
        if messaging is None:
            return False

        from .models import PushDevice

        tokens = list(
            PushDevice.objects.filter(user_id=user_id).values_list('token', flat=True)
        )
        if not tokens:
            return False

        payload = {key: str(value) for key, value in (data or {}).items()}
        image = payload.get('image') or None
        message = messaging.MulticastMessage(
            tokens=tokens,
            notification=_push_notification(title, body, image),
            data=payload,
            android=_android_config(image),
            apns=_apns_config(image),
        )
        result = messaging.send_each_for_multicast(message)
        stale = []
        for index, item in enumerate(result.responses):
            code = str(getattr(item.exception, 'code', '') or '').lower()
            if 'unregistered' in code or 'invalid' in code or 'not-found' in code or 'not_found' in code:
                stale.append(tokens[index])
        if stale:
            PushDevice.objects.filter(token__in=stale).delete()
        return True
    except Exception:
        logger.exception('Could not notify user %s', user_id)
        return False
    finally:
        close_old_connections()


def _remember(topics, title, body, data):
    from .models import InboxNotice

    payload = {key: str(value) for key, value in (data or {}).items()}
    kind = (payload.get('type') or 'announcement')[:30]
    InboxNotice.objects.bulk_create([
        InboxNotice(
            audience=topic,
            title=title[:120],
            body=body,
            kind=kind,
            payload=payload,
        )
        for topic in topics
    ])


def _remember_user(user_id, title, body, data):
    from .models import InboxNotice

    payload = {key: str(value) for key, value in (data or {}).items()}
    InboxNotice.objects.create(
        audience='user',
        user_id=user_id,
        title=title[:120],
        body=body,
        kind=(payload.get('type') or 'order_status')[:30],
        payload=payload,
    )


def _push_notification(title, body, image):
    from firebase_admin import messaging

    return messaging.Notification(title=title, body=body, image=image)


def _android_config(image):
    from firebase_admin import messaging

    note = {
        'channel_id': 'aswaq_alerts',
        'sound': 'default',
        'icon': 'ic_notification',
        'color': '#073B4C',
    }
    if image:
        note['image'] = image
    return messaging.AndroidConfig(
        priority='high',
        notification=messaging.AndroidNotification(**note),
    )


def _apns_config(image):
    from firebase_admin import messaging

    return messaging.APNSConfig(
        fcm_options=messaging.APNSFCMOptions(image=image) if image else None,
        payload=messaging.APNSPayload(
            aps=messaging.Aps(sound='default', mutable_content=bool(image)),
        ),
    )


def _messaging():
    global _READY, _UNAVAILABLE
    if _UNAVAILABLE:
        return None
    import firebase_admin
    from firebase_admin import credentials, messaging

    if not _READY:
        path = os.environ.get(
            'FIREBASE_CREDENTIALS',
            settings.BASE_DIR / 'firebase-service-account.json',
        )
        if not os.path.exists(path):
            logger.warning('Firebase credentials file is missing at %s', path)
            _UNAVAILABLE = True
            return None
        firebase_admin.initialize_app(credentials.Certificate(str(path)))
        _READY = True
    return messaging
