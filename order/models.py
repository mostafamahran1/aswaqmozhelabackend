from django.db import models
from operator import mod
from django.contrib.auth.models import User
from django.utils import timezone
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey

# Create your models here.


class OrderStatus(models.TextChoices):
    PROCESSING = 'Processing'
    SHIPPED = 'Shipped'
    DELIVERED = 'Delivered'
    CANCELED = 'Canceled'

class PaymentStatus(models.TextChoices):
    PAID = 'Paid'
    UNPAID = 'Unpaid'
    
class PaymentMode(models.TextChoices):
    COD = 'COD'  # cash_on_delivered
    CARD = 'CARD'

class Order(models.Model):
    city = models.CharField(max_length=400,default="",blank=False)
    zip_code = models.CharField(max_length=100,default="",blank=False)
    street = models.CharField(max_length=500,default="",blank=False)
    state = models.CharField(max_length=100,default="",blank=False)
    country = models.CharField(max_length=1000,default="",blank=False)
    phone_no = models.CharField(max_length=100,default="",blank=False)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    payment_status = models.CharField(max_length=30,choices=PaymentStatus.choices,default=PaymentStatus.UNPAID)
    payment_mode = models.CharField(max_length=30,choices=PaymentMode.choices,default=PaymentMode.COD)
    status = models.CharField(max_length=60,choices=OrderStatus.choices,default=OrderStatus.PROCESSING)
    user = models.ForeignKey(User , null=True, on_delete=models.SET_NULL )
    createAT = models.DateTimeField(default=timezone.now)
    coupon = models.ForeignKey('Coupon', null=True, blank=True, on_delete=models.SET_NULL)
    coupon_code = models.CharField(
        max_length=50, blank=True, default='', verbose_name='البرومو كود',
        help_text='الكود اللي استخدمه العميل، ويفضل ظاهر حتى لو الكوبون اتمسح بعد كده.',
    )
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    standard_delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    free_delivery = models.BooleanField(default=False)
    device_id = models.CharField(max_length=128, blank=True, default='', db_index=True)
    expected_delivery_start = models.DateField(null=True, blank=True)
    expected_delivery_end = models.DateField(null=True, blank=True)

    def __str__(self):
        return str(self.id)
    


class OrderItem(models.Model):
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE, null=True)  # جعل الحقل nullable
    object_id = models.PositiveIntegerField(null=True)  # جعل الحقل nullable
    product = GenericForeignKey('content_type', 'object_id')

    # 🔗 الربط مع المتغير المحدد (يجوز أن يكون فارغاً لو المنتج ملوش ألوان/مقاسات)
    variant = models.ForeignKey('allproducts.ProductVariant', null=True, blank=True, on_delete=models.SET_NULL, related_name='order_items')
    
    # 📸 كاش لحفظ تفاصيل المتغير وقت الشراء لحماية الفواتير القديمة من التعديل
    color_name = models.CharField(max_length=100, blank=True, null=True)
    color_code = models.CharField(max_length=50, blank=True, null=True)
    size = models.CharField(max_length=50, blank=True, null=True)

    order = models.ForeignKey(Order, null=True, on_delete=models.CASCADE, related_name='orderitems')
    name = models.CharField(max_length=200, default="", blank=False)
    quantity = models.IntegerField(default=1)
    price = models.DecimalField(max_digits=7, decimal_places=2, blank=False)
    primary_image = models.URLField(max_length=200, blank=True, null=True)

    def __str__(self):
        return f"{self.name} ({self.color_name or 'No Variant'})"


class Coupon(models.Model):
    CATEGORIES = [
        ('', 'كل الأقسام'),
        ('Toys', 'اللعب'),
        ('Shein', 'الملابس'),
        ('Foods', 'الأكل'),
        ('Fav', 'الفاكهة والخضار'),
        ('Pharmacy', 'الصيدلية'),
        ('Phones', 'الموبايلات'),
        ('Spices', 'العطارة'),
        ('Supermarket', 'السوبر ماركت'),
        ('Veils', 'الطرح'),
        ('Socks', 'الشرابات'),
        ('Birthday', 'أعياد الميلاد'),
        ('Gifts', 'الهدايا'),
        ('Accessories', 'الإكسسوارات'),
        ('Library', 'المكتبة'),
    ]

    code = models.CharField(max_length=50, unique=True)
    discount_percent = models.IntegerField(default=0)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    min_order_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    category = models.CharField(
        max_length=30, blank=True, default='', choices=CATEGORIES,
        verbose_name='القسم',
        help_text='سيبه فاضي لو الكود لكل الأقسام. لو اخترت قسم، الخصم يتحسب على منتجات القسم ده بس.',
    )
    max_uses = models.PositiveIntegerField(
        null=True, blank=True, verbose_name='الحد العام',
        help_text='عدد الاستخدام لكل العملاء سوا. سيبه فاضي لو مفيش سقف.',
    )
    max_uses_per_user = models.PositiveIntegerField(
        null=True, blank=True, default=1, verbose_name='حد كل عميل',
        help_text='1 يعني مرة واحدة لكل عميل. سيبه فاضي لو العميل يقدر يستخدمه بلا حد.',
    )
    starts_at = models.DateTimeField(
        null=True, blank=True, verbose_name='يبدأ من',
        help_text='سيبه فاضي لو الكود شغال من دلوقتي.',
    )
    is_active = models.BooleanField(default=True)
    expiry_date = models.DateTimeField()

    def __str__(self):
        return self.code


class SavedAddress(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='saved_addresses')
    label = models.CharField(max_length=40, default='البيت')
    phone_no = models.CharField(max_length=20)
    governorate = models.CharField(max_length=100)
    city = models.CharField(max_length=200)
    street = models.CharField(max_length=500)
    country = models.CharField(max_length=100, default='مصر')
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-is_default', '-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user'],
                condition=models.Q(is_default=True),
                name='one_default_address_per_user',
            ),
        ]

    def __str__(self):
        return f'{self.user_id} - {self.label}'


class FirstDeliveryGift(models.Model):
    """Remembers a used first-order delivery gift after the account is deleted."""

    phone_key = models.CharField(max_length=20, unique=True, null=True, blank=True)
    device_key = models.CharField(max_length=128, unique=True, null=True, blank=True)
    order = models.ForeignKey(
        Order, null=True, blank=True, on_delete=models.SET_NULL, related_name='delivery_gifts',
    )
    user = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name='delivery_gifts',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.phone_key or self.device_key or str(self.pk)


class DeliveryGovernorate(models.Model):
    name = models.CharField(max_length=100, unique=True)
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.name} - {self.delivery_fee} EGP"


# 🆕 موديل تتبع استخدام الكوبونات لكل مستخدم
class CouponUsage(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='coupon_usages')
    coupon = models.ForeignKey(Coupon, on_delete=models.CASCADE, related_name='usages')
    order = models.ForeignKey(Order, null=True, blank=True, on_delete=models.SET_NULL, related_name='coupon_usages')
    used_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.coupon.code}"