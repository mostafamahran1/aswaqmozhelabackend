from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view , permission_classes
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated , IsAdminUser , BasePermission
from rest_framework import status
from allproducts.models import ProductVariant
from products.models import LibraryProduct
from django.db import IntegrityError, transaction
from django.db.models import Count, Prefetch
from shein.models import SheinProduct
from foods.models import FoodsProduct
from fruitsandvegetables.models import FavProduct
from pharmacy.models import PharmacyProduct
from phones.models import PhonesProduct
from products.models import LibraryProduct
from spices.models import SpicesProduct
from django.contrib.contenttypes.models import ContentType
from supermarket.models import SupermarketProduct
from toys.models import ToysProduct
from veils.models import VeilsProduct
from socks.models import SocksProduct
from birthday.models import BirthdayProduct
from gifts.models import GiftsProduct
from accessories.models import AccessoriesProduct
from notifications.services import notify_user_later, send_later
from reviews.models import AppFeedback
from .serializers import AdminCouponSerializer, OrderSerializer
from .coupons import CouponError, category_label, price_lines, quote_coupon
from .delivery_window import delivery_window
from .gift import attach_gift, gift_is_used, release_gift, remember_gift, request_device_id, reserve_gift
from .status_notice import customer_status_message
from .models import Order, OrderItem, OrderStatus, DeliveryGovernorate, Coupon, CouponUsage
from django.contrib.auth.models import User
from decimal import Decimal

# Create your views here.


def _with_feedback(queryset):
    return queryset.prefetch_related(
        Prefetch('appfeedback_set', queryset=AppFeedback.objects.order_by('-created_at'))
    )


class IsSuperuserOrStaff(BasePermission):
    def has_permission(self, request, view):
        return request.user and (request.user.is_staff or request.user.is_superuser)


class IsSuperuserOnly(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_superuser)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_all_orders(request):
    orders = _with_feedback(Order.objects.all())
    serializer = OrderSerializer(orders, many=True, context={'request': request})
    return Response({'orders':serializer.data})

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_user_orders(request):
    user = request.user
    orders = _with_feedback(Order.objects.filter(user=user))
    serializer = OrderSerializer(orders, many=True, context={'request': request})
    return Response({'orders': serializer.data})

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_order(request,pk):
    order = get_object_or_404(_with_feedback(Order.objects.all()), id=pk)

    serializer = OrderSerializer(order, many=False, context={'request': request})
    return Response({'order':serializer.data})


@api_view(['PUT'])
@permission_classes([IsAuthenticated, IsSuperuserOrStaff])
def process_order(request,pk):
    order = get_object_or_404(Order , id = pk)
    new_status = request.data.get('status')
    allowed = {choice.value for choice in OrderStatus}
    if new_status not in allowed:
        return Response({'error': 'حالة الأوردر غير صحيحة'}, status=status.HTTP_400_BAD_REQUEST)

    previous = order.status
    if previous != new_status:
        order.status = new_status
        order.save(update_fields=['status'])
        if order.status == OrderStatus.CANCELED:
            release_gift(order)
        elif previous == OrderStatus.CANCELED:
            remember_gift(order)
        if order.user_id:
            title, body = customer_status_message(order)
            notify_user_later(
                order.user_id,
                title,
                body,
                {
                    'type': 'order_status',
                    'order_id': order.id,
                    'status': order.status,
                },
            )

    serializer = OrderSerializer(order, many=False, context={'request': request})
    return Response({'order':serializer.data})


@api_view(['DELETE'])
@permission_classes([IsAuthenticated, IsSuperuserOrStaff])
def delete_order(request,pk):
    order = get_object_or_404(Order , id = pk)
    release_gift(order)
    order.delete()

    return Response({'order':"order is deleted"})


def calculate_delivery_fee(state):

    governorate = DeliveryGovernorate.objects.filter(
        name__iexact=state
    ).first()

    if governorate:
        return float(governorate.delivery_fee)

    return 35.0


def customer_gets_free_delivery(user, phones=(), device_id=None):
    """One gift for the account, the phone number, and the device."""
    return not gift_is_used(user, phones, device_id)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def welcome_offer(request):
    phone = request.query_params.get('phone', '')
    device = request_device_id(request)
    eligible = customer_gets_free_delivery(
        request.user,
        phones=[phone] if phone else [],
        device_id=device,
    )
    return Response({
        'eligible': eligible,
        'user_id': request.user.id,
        'offer': 'first_order_free_delivery' if eligible else None,
    })

@api_view(['GET'])
@permission_classes([AllowAny])
def get_governorates(request):

    governorates = DeliveryGovernorate.objects.all().order_by('name')

    return Response({
        "governorates": [
            {
                "name": gov.name,
                "delivery_fee": gov.delivery_fee
            }
            for gov in governorates
        ]
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def new_order(request):
    user = request.user
    data = request.data

    # 💡 تنويه: تأكد أن الاسم في الفرونت اند Flutter مطابق تماماً لـ 'order_items'
    order_items = data.get('order_items', data.get('order_Items', []))
    coupon_code = data.get('coupon_code', None)
    state = data.get('state', 'default_state')

    if not order_items:
        return Response({'error': 'No order items received'}, status=status.HTTP_400_BAD_REQUEST)

    product_model_map = {
        'Shein': SheinProduct, 'Foods': FoodsProduct, 'Fav': FavProduct,
        'Pharmacy': PharmacyProduct, 'Phones': PhonesProduct, 'Spices': SpicesProduct,
        'Supermarket': SupermarketProduct, 'Toys': ToysProduct, 'Veils': VeilsProduct,
        'Socks': SocksProduct, 'Birthday': BirthdayProduct, 'Gifts': GiftsProduct,
        'Accessories': AccessoriesProduct, 'Library': LibraryProduct
    }

    try:
        with transaction.atomic():
            # ========================
            # 1️⃣ CALCULATE SUBTOTAL
            # ========================
            subtotal = Decimal('0.00')
            priced_lines = []

            for item in order_items:
                product_id = item['product']
                model_name = item['model_name']
                quantity = int(item['quantity'])
                variant_id = item.get('variant_id')

                ProductModel = product_model_map.get(model_name)
                if not ProductModel:
                    return Response({'error': f'Invalid model name: {model_name}'}, status=status.HTTP_400_BAD_REQUEST)

                product = ProductModel.objects.filter(id=product_id).first()
                if not product:
                    return Response({'error': f'Product not found: {product_id}'}, status=status.HTTP_400_BAD_REQUEST)

                if variant_id:
                    variant = ProductVariant.objects.filter(id=variant_id).first()
                    if not variant:
                        return Response({'error': f'Variant not found: {variant_id}'}, status=status.HTTP_400_BAD_REQUEST)
                    if variant.stock < quantity:
                        return Response({'error': f'Not enough stock for variant: {variant.color_name}'}, status=status.HTTP_400_BAD_REQUEST)
                    
                    # استخدام السعر المحسوب تلقائياً من الموديل بدقة Decimal
                    item_price = variant.price
                else:
                    if product.stock < quantity:
                        return Response({'error': f'Not enough stock for product: {product.name}'}, status=status.HTTP_400_BAD_REQUEST)
                    item_price = product.price

                line_total = item_price * quantity
                subtotal += line_total
                priced_lines.append((model_name, line_total))

            # ========================
            # 2️⃣ DELIVERY FEE & TOTAL
            # ========================
            User.objects.select_for_update().get(pk=user.pk)
            standard_fee = Decimal(str(calculate_delivery_fee(state))).quantize(Decimal('0.01'))
            device = request_device_id(request)
            free_delivery = customer_gets_free_delivery(
                user,
                phones=[data.get('phone_no', '')],
                device_id=device,
            )
            gift = None
            if free_delivery:
                gift = reserve_gift(user, data.get('phone_no', ''), device)
                if gift is False:
                    free_delivery = False
                    gift = None
            delivery_fee = Decimal('0.00') if free_delivery else standard_fee
            total_amount = subtotal + delivery_fee

            # ========================
            # 3️⃣ COUPON SYSTEM
            # ========================
            coupon_obj = None
            discount = Decimal('0.00')

            if coupon_code:
                try:
                    coupon_obj, discount, _eligible = quote_coupon(
                        coupon_code, user, priced_lines, lock=True,
                    )
                    total_amount = subtotal - discount + delivery_fee
                except CouponError as error:
                    transaction.set_rollback(True)
                    return Response({'error': error.message}, status=error.status)

            # ========================
            # 4️⃣ CREATE ORDER
            # ========================
            arrival_start, arrival_end = delivery_window()
            order = Order.objects.create(
                user=user, city=data['city'], zip_code=data['zip_code'],
                street=data['street'], state=state, phone_no=data['phone_no'],
                country=data['country'], total_amount=total_amount,
                coupon=coupon_obj,
                coupon_code=coupon_obj.code if coupon_obj else '',
                discount_amount=discount,
                delivery_fee=delivery_fee,
                standard_delivery_fee=standard_fee,
                free_delivery=free_delivery,
                device_id=device or '',
                expected_delivery_start=arrival_start,
                expected_delivery_end=arrival_end,
            )

            # 🆕 تسجيل استخدام الكوبون للمستخدم الحالي
            if coupon_obj:
                CouponUsage.objects.create(user=user, coupon=coupon_obj, order=order)
            attach_gift(gift, order)

            # ========================
            # 5️⃣ CREATE ORDER ITEMS & UPDATE STOCK
            # ========================
            for item in order_items:
                product_id = item['product']
                model_name = item['model_name']
                quantity = int(item['quantity'])
                variant_id = item.get('variant_id')

                ProductModel = product_model_map.get(model_name)
                product = ProductModel.objects.get(id=product_id)

                variant_obj = None
                color_name, color_code, size = None, None, None
                item_price = product.price
                
                # معالجة ذكية للرابط سواء كان محلي أو على AWS S3
                def get_absolute_url(image_field):
                    if not image_field:
                        return None
                    if image_field.url.startswith('http'):
                        return image_field.url
                    return request.build_absolute_uri(image_field.url)

                item_image = get_absolute_url(product.primary_image)

                if variant_id:
                    variant_obj = ProductVariant.objects.get(id=variant_id)
                    item_price = variant_obj.price
                    color_name = variant_obj.color_name
                    color_code = variant_obj.color_code
                    size = variant_obj.size
                    
                    if variant_obj.variant_image1:
                        item_image = get_absolute_url(variant_obj.variant_image1)

                OrderItem.objects.create(
                    content_type=ContentType.objects.get_for_model(product),
                    object_id=product.id,
                    variant=variant_obj,
                    color_name=color_name,
                    color_code=color_code,
                    size=size,
                    order=order,
                    name=product.name,
                    quantity=quantity,
                    price=item_price,
                    primary_image=item_image
                )

                # إدارة خصم المخازن
                if variant_obj:
                    variant_obj.stock -= quantity
                    variant_obj.save()
                else:
                    product.stock -= quantity
                
                product.orders_count += quantity
                product.save(update_fields=(
                    ['orders_count'] if variant_obj else ['stock', 'orders_count']
                ))

            serializer = OrderSerializer(order, context={'request': request})
            customer_name = (user.get_full_name() or '').strip() or user.username
            order_id = order.id
            send_later(
                ['admins', 'staff'],
                'أوردر جديد',
                f'{customer_name} طلب أوردر رقم {order_id}',
                {'type': 'order', 'order_id': order_id},
            )

            return Response({
                "order": serializer.data,
                "subtotal": float(subtotal),
                "delivery_fee": float(delivery_fee),
                "standard_delivery_fee": float(standard_fee),
                "free_delivery": free_delivery,
                "expected_delivery_start": arrival_start.isoformat(),
                "expected_delivery_end": arrival_end.isoformat(),
                "discount_amount": float(discount),
                "coupon_used": coupon_obj is not None,
                "coupon_code": coupon_obj.code if coupon_obj else '',
                "total_amount": float(total_amount)
            })

    except Exception as e:
        return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def validate_coupon(request):
    coupon_code = request.data.get("coupon_code")
    items = request.data.get("items") or request.data.get("order_items") or []
    try:
        if items:
            _subtotal, lines = price_lines(items)
        else:
            subtotal = Decimal(str(request.data.get("subtotal", 0) or 0))
            lines = [('', subtotal)]
        coupon, discount, eligible = quote_coupon(coupon_code, request.user, lines)
    except CouponError as error:
        return Response({"valid": False, "message": error.message}, status=error.status)
    except (TypeError, ValueError, AttributeError):
        return Response({"valid": False, "message": "بيانات السلة غير صحيحة"}, status=400)

    return Response({
        "valid": True,
        "code": coupon.code,
        "discount": float(discount),
        "eligible_amount": float(eligible),
        "category": coupon.category,
        "category_label": category_label(coupon.category),
        "discount_percent": coupon.discount_percent,
        "discount_amount": float(coupon.discount_amount),
        "message": f"اتطبق كود {coupon.code} وخصم {discount}",
    })


def _admin_coupon_rows():
    return Coupon.objects.annotate(used_count=Count('usages')).order_by('-id')


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, IsSuperuserOnly])
def admin_coupons(request):
    if request.method == 'GET':
        rows = _admin_coupon_rows()
        return Response({'coupons': AdminCouponSerializer(rows, many=True).data})

    serializer = AdminCouponSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        coupon = serializer.save()
    except IntegrityError:
        return Response({'error': 'الكود ده موجود قبل كده'}, status=400)
    saved = _admin_coupon_rows().get(pk=coupon.pk)
    return Response(AdminCouponSerializer(saved).data, status=201)


@api_view(['PATCH'])
@permission_classes([IsAuthenticated, IsSuperuserOnly])
def admin_coupon_detail(request, pk):
    coupon = get_object_or_404(Coupon, pk=pk)
    serializer = AdminCouponSerializer(coupon, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    try:
        coupon = serializer.save()
    except IntegrityError:
        return Response({'error': 'الكود ده موجود قبل كده'}, status=400)
    saved = _admin_coupon_rows().get(pk=coupon.pk)
    return Response(AdminCouponSerializer(saved).data)