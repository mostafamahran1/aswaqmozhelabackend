import logging

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from allproducts.visual_signature import (
    MIN_VISUAL_SCORE,
    VisualImageError,
    signature_from_bytes,
    visual_score,
)

logger = logging.getLogger(__name__)


def remember_product(product):
    from urllib.request import Request, urlopen

    from allproducts.models import ProductVisual

    field = getattr(product, 'primary_image', None)
    if not field:
        ProductVisual.objects.filter(model_name=product.model_name, product_id=product.id).delete()
        return
    try:
        url = field.url
        if url.startswith('http://') or url.startswith('https://'):
            with urlopen(Request(url, headers={'User-Agent': 'aswaq-visual'}), timeout=20) as response:
                raw = response.read()
        else:
            field.open('rb')
            try:
                raw = field.read()
            finally:
                field.close()
        signature = signature_from_bytes(raw)
    except Exception as exc:
        logger.warning('Could not index %s %s: %s', product.model_name, product.id, exc)
        return
    ProductVisual.objects.update_or_create(
        model_name=product.model_name,
        product_id=product.id,
        defaults={'signature': signature},
    )


@csrf_exempt
def search_by_image(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'الطريقة دي مش مدعومة'}, status=405, json_dumps_params={'ensure_ascii': False})
    upload = request.FILES.get('image')
    if upload is None:
        return JsonResponse({'error': 'اختار صورة الأول.'}, status=400, json_dumps_params={'ensure_ascii': False})
    try:
        signature = signature_from_bytes(upload.read())
    except VisualImageError as exc:
        return JsonResponse({'error': exc.message}, status=400, json_dumps_params={'ensure_ascii': False})

    from allproducts.models import ProductVisual
    from allproducts.views import MODEL_MAPPING, _product_payload

    category = (request.POST.get('category') or '').strip()
    if category == 'Clothes':
        category = 'Shein'
    include_hidden = request.POST.get('include_hidden') == '1'
    rows = ProductVisual.objects.all()
    if category:
        rows = rows.filter(model_name__iexact=category)
    indexed = rows.count()
    if indexed == 0:
        return JsonResponse(
            {'products': [], 'indexed': 0, 'error': 'بحث الصور لسه بيتجهز. حاول كمان شوية.'},
            status=200,
            json_dumps_params={'ensure_ascii': False},
        )

    ranked = []
    for row in rows.iterator():
        score = visual_score(signature, row.signature)
        if score >= MIN_VISUAL_SCORE:
            ranked.append((score, row.model_name, row.product_id))
    ranked.sort(key=lambda item: item[0], reverse=True)

    aliases = {'Shein': 'Clothes'}
    grouped = {}
    for _score, model_name, product_id in ranked[:40]:
        grouped.setdefault(model_name, []).append(product_id)
    found = {}
    for model_name, ids in grouped.items():
        model = MODEL_MAPPING.get(model_name) or MODEL_MAPPING.get(aliases.get(model_name, ''))
        if model is None:
            continue
        for product in model.objects.filter(id__in=ids).prefetch_related('variants'):
            found[(product.model_name, product.id)] = product

    products = []
    for score, model_name, product_id in ranked:
        product = found.get((model_name, product_id))
        if product is None:
            continue
        if not include_hidden and (not product.is_active or not product.is_available):
            continue
        payload = _product_payload(product, request)
        payload['visual_score'] = round(score, 3)
        products.append(payload)
        if len(products) == 16:
            break
    return JsonResponse(
        {'products': products, 'indexed': indexed},
        json_dumps_params={'ensure_ascii': False},
    )
