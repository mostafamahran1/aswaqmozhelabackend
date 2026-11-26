import logging

from django.db.models.signals import post_save, pre_save

from .services import send_later

logger = logging.getLogger(__name__)

PRODUCT_LABELS = (
    'accessories.AccessoriesProduct',
    'birthday.BirthdayProduct',
    'foods.FoodsProduct',
    'fruitsandvegetables.FavProduct',
    'gifts.GiftsProduct',
    'pharmacy.PharmacyProduct',
    'phones.PhonesProduct',
    'products.LibraryProduct',
    'shein.SheinProduct',
    'socks.SocksProduct',
    'spices.SpicesProduct',
    'supermarket.SupermarketProduct',
    'toys.ToysProduct',
    'veils.VeilsProduct',
)


def _public_url(field):
    if not field:
        return ''
    name = getattr(field, 'name', '') or ''
    storage = getattr(field, 'storage', None)
    if storage is not None and name:
        try:
            url = storage.url(name)
            if isinstance(url, str) and url.startswith('http'):
                return url
        except Exception:
            pass
    try:
        url = field.url
    except Exception:
        return ''
    return url if isinstance(url, str) and url.startswith('http') else ''


def _with_image(data, field):
    image = _public_url(field)
    if image:
        data['image'] = image
    return data


def _number(value):
    if value is None:
        return 0.0
    return float(value)


def remember_discount(sender, instance, update_fields=None, **kwargs):
    if update_fields is not None and 'discount_percentage' not in update_fields:
        instance._previous_discount = _number(instance.discount_percentage)
        return
    instance._previous_discount = None
    if not instance.pk:
        return
    try:
        previous = sender.objects.filter(pk=instance.pk).values_list(
            'discount_percentage', flat=True
        ).first()
        instance._previous_discount = _number(previous)
    except Exception:
        logger.exception('Could not read the previous discount for %s', instance.pk)


def notify_product(sender, instance, created, update_fields=None, **kwargs):
    if (
        not created
        and update_fields is not None
        and 'discount_percentage' not in update_fields
    ):
        return
    try:
        name = instance.name
        discount = _number(instance.discount_percentage)
        previous = getattr(instance, '_previous_discount', None)
        percent = f'{discount:g}'
        if created and discount > 0:
            send_later(
                ['customers', 'staff'],
                'خصم جديد',
                f'{name} عليه خصم {percent}%',
                _with_image(
                    {'type': 'discount', 'product_id': instance.pk, 'model_name': instance.model_name},
                    getattr(instance, 'primary_image', None),
                ),
            )
            return
        if created:
            send_later(
                ['customers'],
                'منتج جديد',
                name,
                _with_image(
                    {'type': 'product', 'product_id': instance.pk, 'model_name': instance.model_name},
                    getattr(instance, 'primary_image', None),
                ),
            )
            return
        if previous is not None and discount > previous and discount > 0:
            send_later(
                ['customers', 'staff'],
                'خصم جديد',
                f'{name} عليه خصم {percent}%',
                _with_image(
                    {'type': 'discount', 'product_id': instance.pk, 'model_name': instance.model_name},
                    getattr(instance, 'primary_image', None),
                ),
            )
    except Exception:
        logger.exception('Could not prepare a product notification')


def notify_offer(sender, instance, created, **kwargs):
    if not created:
        return
    try:
        send_later(
            ['customers'],
            'عرض جديد',
            instance.title or 'عرض جديد',
            _with_image(
                {'type': 'offer', 'offer_id': instance.pk},
                getattr(instance, 'image', None),
            ),
        )
    except Exception:
        logger.exception('Could not prepare an offer notification')


def notify_release(sender, instance, created, **kwargs):
    if not created:
        return
    try:
        send_later(
            ['customers', 'staff', 'admins'],
            instance.title or 'تحديث جديد',
            instance.message,
            {
                'type': 'app_update',
                'build': instance.build_number,
                'version': instance.version_name,
                'store_url': instance.store_url or '',
            },
        )
    except Exception:
        logger.exception('Could not prepare an app update notification')


def connect_signals():
    from django.apps import apps
    from offerspaner.models import Image, TopBannerImage

    for label in PRODUCT_LABELS:
        model = apps.get_model(label)
        pre_save.connect(remember_discount, sender=model, dispatch_uid=f'discount-{label}')
        post_save.connect(notify_product, sender=model, dispatch_uid=f'product-{label}')

    post_save.connect(notify_offer, sender=Image, dispatch_uid='offer-image')
    post_save.connect(notify_offer, sender=TopBannerImage, dispatch_uid='offer-banner')

    from .models import AppRelease
    post_save.connect(notify_release, sender=AppRelease, dispatch_uid='app-release')
