from decimal import Decimal

from django.db.models import Count
from django.utils import timezone

from allproducts.models import ProductVariant
from accessories.models import AccessoriesProduct
from birthday.models import BirthdayProduct
from foods.models import FoodsProduct
from fruitsandvegetables.models import FavProduct
from gifts.models import GiftsProduct
from pharmacy.models import PharmacyProduct
from phones.models import PhonesProduct
from products.models import LibraryProduct
from shein.models import SheinProduct
from socks.models import SocksProduct
from spices.models import SpicesProduct
from supermarket.models import SupermarketProduct
from toys.models import ToysProduct
from veils.models import VeilsProduct

from .models import Coupon, CouponUsage

PRODUCT_MODELS = {
    'Shein': SheinProduct,
    'Foods': FoodsProduct,
    'Fav': FavProduct,
    'Pharmacy': PharmacyProduct,
    'Phones': PhonesProduct,
    'Spices': SpicesProduct,
    'Supermarket': SupermarketProduct,
    'Toys': ToysProduct,
    'Veils': VeilsProduct,
    'Socks': SocksProduct,
    'Birthday': BirthdayProduct,
    'Gifts': GiftsProduct,
    'Accessories': AccessoriesProduct,
    'Library': LibraryProduct,
}

CATEGORY_LABELS = {
    'Shein': 'الملابس',
    'Foods': 'الأكل',
    'Fav': 'الفاكهة والخضار',
    'Pharmacy': 'الصيدلية',
    'Phones': 'الموبايلات',
    'Spices': 'العطارة',
    'Supermarket': 'السوبر ماركت',
    'Toys': 'اللعب',
    'Veils': 'الطرح',
    'Socks': 'الشرابات',
    'Birthday': 'أعياد الميلاد',
    'Gifts': 'الهدايا',
    'Accessories': 'الإكسسوارات',
    'Library': 'المكتبة',
}


class CouponError(Exception):
    def __init__(self, message, status=400):
        self.message = message
        self.status = status


def clean_code(value):
    return ' '.join(str(value or '').split())


def category_label(category):
    if not category:
        return 'كل الأقسام'
    return CATEGORY_LABELS.get(category, category)


def price_lines(order_items):
    """Server prices for the cart lines. Returns (subtotal, [(model_name, line_total)])."""
    subtotal = Decimal('0.00')
    lines = []
    for item in order_items:
        model_name = item.get('model_name')
        product_model = PRODUCT_MODELS.get(model_name)
        if product_model is None:
            raise CouponError('في منتج مش معروف في السلة')
        product = product_model.objects.filter(id=item.get('product')).first()
        if product is None:
            raise CouponError('منتج من السلة مش موجود')
        quantity = int(item.get('quantity') or 0)
        if quantity < 1:
            raise CouponError('كمية المنتج غير صحيحة')
        variant_id = item.get('variant_id')
        if variant_id:
            variant = ProductVariant.objects.filter(id=variant_id).first()
            if variant is None:
                raise CouponError('اختيار المنتج مش موجود')
            item_price = variant.price
        else:
            item_price = product.price
        line_total = Decimal(item_price) * quantity
        subtotal += line_total
        lines.append((model_name, line_total))
    return subtotal, lines


def quote_coupon(code, user, lines, lock=False):
    cleaned = clean_code(code)
    if not cleaned:
        raise CouponError('اكتب البرومو كود')

    coupons = Coupon.objects.select_for_update() if lock else Coupon.objects
    coupon = coupons.filter(code__iexact=cleaned, is_active=True).first()
    if coupon is None:
        raise CouponError('البرومو كود غير صحيح', 404)

    now = timezone.now()
    if coupon.starts_at and coupon.starts_at > now:
        raise CouponError('البرومو كود لسه ما بدأش')
    if coupon.expiry_date < now:
        raise CouponError('البرومو كود خلّص')

    eligible = Decimal('0.00')
    for model_name, line_total in lines:
        if coupon.category and model_name != coupon.category:
            continue
        eligible += Decimal(line_total)
    if eligible <= 0:
        if coupon.category:
            raise CouponError(f'البرومو كود ده خاص بـ {category_label(coupon.category)} فقط')
        raise CouponError('مفيش منتجات ينفع عليها البرومو كود')
    if eligible < coupon.min_order_amount:
        raise CouponError(f'أقل مبلغ للبرومو كود هو {coupon.min_order_amount}')

    usage = CouponUsage.objects.filter(coupon=coupon)
    if coupon.max_uses is not None and usage.count() >= coupon.max_uses:
        raise CouponError('البرومو كود خلّص عدد استخدامه')
    if coupon.max_uses_per_user is not None:
        used_by_customer = usage.filter(user=user).count()
        if used_by_customer >= coupon.max_uses_per_user:
            if coupon.max_uses_per_user == 1:
                raise CouponError('استخدمت البرومو كود ده مرة قبل كده')
            raise CouponError('وصلت للحد المسموح ليك من البرومو كود ده')

    if coupon.discount_percent > 0:
        discount = (eligible * Decimal(coupon.discount_percent)) / Decimal('100')
    else:
        discount = min(Decimal(coupon.discount_amount), eligible)
    discount = discount.quantize(Decimal('0.01'))
    if discount <= 0:
        raise CouponError('البرومو كود من غير خصم')
    return coupon, discount, eligible


def usage_summary(coupon):
    row = CouponUsage.objects.filter(coupon=coupon).aggregate(total=Count('id'))
    return row['total'] or 0
