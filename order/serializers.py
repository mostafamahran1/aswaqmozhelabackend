from decimal import Decimal

from rest_framework import serializers
from .coupons import CATEGORY_LABELS, category_label, clean_code
from .delivery_window import window_for_order
from .models import Coupon, Order, OrderItem
from django.contrib.auth.models import User

class OrderItemsSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = "__all__"

class OrderSerializer(serializers.ModelSerializer):
    createAT = serializers.DateTimeField(format="%Y-%m-%d %H:%M:%S", read_only=True)
    orderitems = serializers.SerializerMethodField(method_name="get_order_items", read_only=True)
    user_full_name = serializers.SerializerMethodField(method_name="get_user_full_name", read_only=True)  # لتسلسل اسم المستخدم
    app_feedback = serializers.SerializerMethodField()
    expected_delivery_start = serializers.SerializerMethodField()
    expected_delivery_end = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id", "city", "zip_code", "street", "state", 
            "country", "phone_no", "total_amount", "payment_status", 
            "payment_mode", "status", "user", "createAT", "orderitems", "user_full_name",
            "delivery_fee", "standard_delivery_fee", "free_delivery",
            "discount_amount", "coupon_code", "app_feedback",
            "expected_delivery_start", "expected_delivery_end",
        ]

    def get_expected_delivery_start(self, obj):
        start, _ = window_for_order(obj)
        return start.isoformat()

    def get_expected_delivery_end(self, obj):
        _, end = window_for_order(obj)
        return end.isoformat()

    def get_app_feedback(self, obj):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if not user or not user.is_authenticated:
            return None
        if not (user.is_staff or user.is_superuser or obj.user_id == user.id):
            return None
        feedbacks = list(obj.appfeedback_set.all())
        if not feedbacks:
            return None
        feedback = max(feedbacks, key=lambda item: item.created_at)
        return {
            'rating': feedback.rating,
            'suggestion': feedback.suggestion,
        }

    def get_order_items(self, obj):
        order_items = obj.orderitems.all()
        serializer = OrderItemsSerializer(order_items, many=True)
        return serializer.data

    def get_user_full_name(self, obj):
        if obj.user:
            full_name = f"{obj.user.first_name} {obj.user.last_name}"
            return full_name
        return "Unknown User"


class AdminCouponSerializer(serializers.ModelSerializer):
    used_count = serializers.SerializerMethodField()
    category_label = serializers.SerializerMethodField()
    max_uses = serializers.IntegerField(required=False, allow_null=True)
    max_uses_per_user = serializers.IntegerField(required=False, allow_null=True)
    expiry_date = serializers.DateTimeField(required=False)
    starts_at = serializers.DateTimeField(required=False, allow_null=True)

    class Meta:
        model = Coupon
        fields = (
            'id', 'code', 'discount_percent', 'discount_amount', 'min_order_amount',
            'category', 'category_label', 'max_uses', 'max_uses_per_user',
            'starts_at', 'is_active', 'expiry_date', 'used_count',
        )
        extra_kwargs = {
            'category': {'required': False, 'allow_blank': True},
            'discount_percent': {'required': False},
            'discount_amount': {'required': False},
            'min_order_amount': {'required': False},
            'is_active': {'required': False},
        }

    def get_used_count(self, obj):
        value = getattr(obj, 'used_count', None)
        if isinstance(value, int):
            return value
        return obj.usages.count()

    def get_category_label(self, obj):
        return category_label(obj.category)

    def validate_code(self, value):
        cleaned = clean_code(value)
        if not cleaned:
            raise serializers.ValidationError('اكتب كود الخصم')
        if len(cleaned) > 50:
            raise serializers.ValidationError('الكود أطول من 50 حرف')
        taken = Coupon.objects.filter(code__iexact=cleaned)
        if self.instance is not None:
            taken = taken.exclude(pk=self.instance.pk)
        if taken.exists():
            raise serializers.ValidationError('الكود ده موجود قبل كده')
        return cleaned

    def validate_category(self, value):
        if not value:
            return ''
        if value not in CATEGORY_LABELS:
            raise serializers.ValidationError('القسم مش معروف')
        return value

    def validate_discount_percent(self, value):
        if value < 0 or value > 100:
            raise serializers.ValidationError('النسبة من 0 إلى 100')
        return value

    def validate_max_uses(self, value):
        if value is not None and value < 1:
            raise serializers.ValidationError('الحد العام لازم يكون 1 أو أكتر، أو فاضي لو بلا سقف')
        return value

    def validate_max_uses_per_user(self, value):
        if value is not None and value < 1:
            raise serializers.ValidationError('حد العميل لازم يكون 1 أو أكتر، أو فاضي لو بلا حد')
        return value

    def validate(self, attrs):
        creating = self.instance is None
        percent = int(attrs.get(
            'discount_percent',
            getattr(self.instance, 'discount_percent', 0) or 0,
        ))
        amount = Decimal(str(attrs.get(
            'discount_amount',
            getattr(self.instance, 'discount_amount', 0) or 0,
        )))
        touches_discount = (
            creating or 'discount_percent' in attrs or 'discount_amount' in attrs
        )
        if touches_discount:
            if percent > 0:
                attrs['discount_percent'] = percent
                attrs['discount_amount'] = Decimal('0.00')
            elif amount > 0:
                attrs['discount_percent'] = 0
                attrs['discount_amount'] = amount
            else:
                raise serializers.ValidationError({'error': 'اكتب نسبة خصم أو مبلغ خصم'})
        if creating and 'expiry_date' not in attrs:
            raise serializers.ValidationError({'expiry_date': 'حدد تاريخ انتهاء الكود'})
        if creating or 'starts_at' in attrs or 'expiry_date' in attrs:
            starts = attrs.get('starts_at', getattr(self.instance, 'starts_at', None))
            expiry = attrs.get('expiry_date', getattr(self.instance, 'expiry_date', None))
            if starts and expiry and starts >= expiry:
                raise serializers.ValidationError({'starts_at': 'تاريخ البداية لازم يكون قبل الانتهاء'})
        if creating or 'min_order_amount' in attrs:
            minimum = Decimal(str(attrs.get(
                'min_order_amount',
                getattr(self.instance, 'min_order_amount', 0) or 0,
            )))
            if minimum < 0:
                raise serializers.ValidationError({'min_order_amount': 'أقل مبلغ مش ممكن يكون بالسالب'})
        if creating and 'max_uses_per_user' not in attrs:
            attrs['max_uses_per_user'] = 1
        return attrs

