import re

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def _phone_key(value):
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


def remember_existing_orders(apps, schema_editor):
    Order = apps.get_model('order', 'Order')
    Gift = apps.get_model('order', 'FirstDeliveryGift')
    seen = set()
    orders = Order.objects.exclude(status='Canceled').order_by('createAT', 'id')
    for order in orders.iterator():
        key = _phone_key(order.phone_no)
        if not key or key in seen:
            continue
        seen.add(key)
        Gift.objects.create(
            phone_key=key,
            user_id=order.user_id,
            order_id=order.id,
        )


def forget_existing_orders(apps, schema_editor):
    Gift = apps.get_model('order', 'FirstDeliveryGift')
    Gift.objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('order', '0018_saved_address'),
    ]

    operations = [
        migrations.AddField(
            model_name='order',
            name='device_id',
            field=models.CharField(blank=True, db_index=True, default='', max_length=128),
        ),
        migrations.CreateModel(
            name='FirstDeliveryGift',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('phone_key', models.CharField(blank=True, max_length=20, null=True, unique=True)),
                ('device_key', models.CharField(blank=True, max_length=128, null=True, unique=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('order', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='delivery_gifts', to='order.order')),
                ('user', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='delivery_gifts', to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.RunPython(remember_existing_orders, forget_existing_orders),
    ]
