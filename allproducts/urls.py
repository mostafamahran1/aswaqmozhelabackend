from django.conf import settings
from django.conf.urls.static import static
from django.urls import path, include
from .views import search_all_products , GetModelNames ,  get_latest_products , get_discounted_products , get_best_selling_products , get_similar_products
from .visual_search import search_by_image

urlpatterns = [
    path('search/visual/', search_by_image, name='search_by_image'),
    path('search/', search_all_products, name='search_all_products'),
    path('model-names/', GetModelNames.as_view(), name='get_model_names'),
    path('latest-products/', get_latest_products, name='get_latest_products'),
    path('discounted-products/', get_discounted_products, name='get_discounted_products'),
    path('best-selling-products/', get_best_selling_products, name='get_best_selling_products'),
    path('products/similar/', get_similar_products, name='get_similar_products'),

    # other URL patterns
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
