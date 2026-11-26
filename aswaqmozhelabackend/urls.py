
from django.contrib import admin
from django.urls import path , include
from django.conf import settings
from django.conf.urls.static import static
from rest_framework_simplejwt.views import TokenObtainPairView

from allproducts.cart_share import share_cart_create, share_cart_json, share_cart_page
from allproducts.share_page import share_product_json, share_product_page

urlpatterns = [
    path('p/<str:model_name>/<int:product_id>/', share_product_page, name='share_product_page'),
    path('c/<str:token>/', share_cart_page, name='share_cart_page'),
    path('api/share/carts/', share_cart_create, name='share_cart_create'),
    path('api/share/carts/<str:token>/', share_cart_json, name='share_cart_json'),
    path('api/share/<str:model_name>/<int:product_id>/', share_product_json, name='share_product_json'),
    path('admin/', admin.site.urls),
    path('api/allproducts/', include('allproducts.urls')),
    path('', include('offerspaner.urls')),
    path('api/library/', include('products.urls')),
    path('api/toys/', include('toys.urls')),
    path('api/veils/', include('veils.urls')),
    path('api/socks/', include('socks.urls')),
    path('api/birthday/', include('birthday.urls')),
    path('api/gifts/', include('gifts.urls')),
    path('api/accessories/', include('accessories.urls')),
    path('api/phones/', include('phones.urls')),
    path('api/clothes/', include('shein.urls')),
    path('api/foods/', include('foods.urls')),
    path('api/fruitsandvedetables/', include('fruitsandvegetables.urls')),
    path('api/pharmacy/', include('pharmacy.urls')),
    path('api/spices/', include('spices.urls')),
    path('api/supermarket/', include('supermarket.urls')),
    path('api/', include('account.urls')),
    path('api/notifications/', include('notifications.urls')),
    path('api/reviews/', include('reviews.urls')),
    path('api/', include('order.urls')),
    path('', include('itemsmainpage.urls')),
    path('api/token/', TokenObtainPairView.as_view()),
]

# تضمين مسارات الوسائط إذا كانت DEBUG مفعلة
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)



handler404 = 'utils.error_view.handler404'
handler500 = 'utils.error_view.handler500'