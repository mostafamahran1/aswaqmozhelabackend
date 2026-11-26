import re

from django.db import IntegrityError, transaction

from .models import FirstDeliveryGift, Order, OrderStatus


def phone_key(value):
    digits = re.sub(r'\D', '', value or '')
    if digits.startswith('00'):
        digits = digits[2:]
    if digits.startswith('20') and len(digits) > 10:
        digits = digits[2:]
    if digits.startswith('0'):
        digits = digits[1:]
    if len(digits) < 8 or len(digits) > 15:
        return None
    return digits[-10:]


def device_key(value):
    text = (value or '').strip()
    if not 8 <= len(text) <= 128:
        return None
    if re.fullmatch(r'[A-Za-z0-9._:-]+', text) is None:
        return None
    return text


def _phones(user, phones):
    keys = []
    for value in phones:
        key = phone_key(value)
        if key and key not in keys:
            keys.append(key)
    if user is not None and getattr(user, 'is_authenticated', False):
        for value in user.saved_addresses.values_list('phone_no', flat=True):
            key = phone_key(value)
            if key and key not in keys:
                keys.append(key)
    return keys


def gift_is_used(user, phones=(), device_id=None):
    """The gift is gone for this account, this phone, or this device."""
    if not user or not getattr(user, 'is_authenticated', False):
        return True
    if user.is_staff or user.is_superuser:
        return True
    if Order.objects.filter(user=user).exclude(status=OrderStatus.CANCELED).exists():
        return True

    keys = _phones(user, phones)
    device = device_key(device_id)
    claims = FirstDeliveryGift.objects.all()
    if claims.filter(user=user).exists():
        return True
    if keys and claims.filter(phone_key__in=keys).exists():
        return True
    if device and (
        claims.filter(device_key=device).exists()
        or Order.objects.exclude(status=OrderStatus.CANCELED).filter(device_id=device).exists()
    ):
        return True
    return False


def request_device_id(request):
    header = request.headers.get('X-Device-Id', '')
    posted = ''
    if hasattr(request, 'data'):
        posted = request.data.get('device_id', '') or ''
    if not posted:
        posted = request.query_params.get('device_id', '') if hasattr(request, 'query_params') else ''
    return device_key(header) or device_key(posted)


def reserve_gift(user, phone, device_id):
    """Claim the phone and device before the order is saved. None if already used."""
    key = phone_key(phone)
    device = device_key(device_id)
    if key is None and device is None:
        return None
    try:
        with transaction.atomic():
            return FirstDeliveryGift.objects.create(
                phone_key=key,
                device_key=device,
                user=user,
            )
    except IntegrityError:
        return False


def attach_gift(gift, order):
    if gift is None:
        return
    gift.order = order
    gift.save(update_fields=['order'])


def release_gift(order):
    FirstDeliveryGift.objects.filter(order=order).delete()


def remember_gift(order):
    if order.status == OrderStatus.CANCELED:
        release_gift(order)
        return
    if FirstDeliveryGift.objects.filter(order=order).exists():
        return
    key = phone_key(order.phone_no)
    device = device_key(order.device_id)
    if key and FirstDeliveryGift.objects.filter(phone_key=key).exists():
        return
    if device and FirstDeliveryGift.objects.filter(device_key=device).exists():
        return
    if key is None and device is None:
        return
    try:
        with transaction.atomic():
            FirstDeliveryGift.objects.create(
                phone_key=key,
                device_key=device,
                user=order.user,
                order=order,
            )
    except IntegrityError:
        return
