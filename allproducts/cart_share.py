import json
from html import escape
from urllib.parse import quote

from django.core.signing import BadSignature, SignatureExpired, dumps, loads
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from allproducts.share_page import PLAY_STORE, _image
from allproducts.views import MODEL_MAPPING

SALT = "aswaq-cart-share"
MAX_AGE = 60 * 60 * 24 * 30
MAX_ITEMS = 30
_MODEL_ALIASES = {"Shein": "Clothes"}


def _model(name):
    return MODEL_MAPPING.get(_MODEL_ALIASES.get(name, name))


def _error(message, status):
    return JsonResponse({"error": message}, status=status, json_dumps_params={"ensure_ascii": False})


def _clean_items(raw):
    if not isinstance(raw, list) or not raw:
        return None, "الكارت فاضي"
    if len(raw) > MAX_ITEMS:
        return None, "الكارت كبير أوي، شارك 30 منتج كحد أقصى"
    cleaned = []
    for row in raw:
        if not isinstance(row, dict):
            return None, "بيانات الكارت مش مظبوطة"
        model_name = str(row.get("model_name") or "").strip()
        if _model(model_name) is None:
            return None, "قسم من المنتجات مش معروف"
        try:
            product_id = int(row.get("product_id"))
            quantity = int(row.get("quantity") or 1)
        except (TypeError, ValueError):
            return None, "بيانات الكارت مش مظبوطة"
        if product_id <= 0:
            return None, "بيانات الكارت مش مظبوطة"
        quantity = min(max(quantity, 1), 99)
        variant_id = 0
        variant_raw = row.get("variant_id")
        if variant_raw not in (None, "", 0, "0"):
            try:
                variant_id = int(variant_raw)
            except (TypeError, ValueError):
                variant_id = 0
            if variant_id < 0:
                variant_id = 0
        cleaned.append(
            {
                "m": model_name,
                "i": product_id,
                "q": quantity,
                "v": variant_id,
                "c": str(row.get("color") or "")[:40],
                "s": str(row.get("size") or "")[:40],
            }
        )
    return cleaned, None


def _load_products(packed):
    grouped = {}
    for row in packed:
        grouped.setdefault(row["m"], set()).add(row["i"])
    found = {}
    for name, ids in grouped.items():
        model = _model(name)
        if model is None:
            continue
        products = model.objects.filter(id__in=ids).prefetch_related("variants")
        for product in products:
            found[(name, product.id)] = product
    return found


def resolve_cart(request, packed):
    found = _load_products(packed)
    items = []
    total = 0.0
    for row in packed:
        product = found.get((row["m"], row["i"]))
        variant = None
        if product is not None and row["v"]:
            variant = next((item for item in product.variants.all() if item.id == row["v"]), None)
        available = (
            product is not None
            and product.is_active
            and product.is_available
            and (variant is None or variant.is_active)
        )
        name = product.name if product is not None else "منتج غير متاح"
        price = 0.0
        image = ""
        if product is not None:
            price = float(product.price)
            image = _image(request, product.primary_image)
        if variant is not None:
            price = float(variant.price)
            if variant.variant_image1:
                image = _image(request, variant.variant_image1)
        line_total = round(price * row["q"], 2) if available else 0.0
        if available:
            total += line_total
        items.append(
            {
                "product_id": row["i"],
                "model_name": row["m"],
                "name": name,
                "quantity": row["q"],
                "price": round(price, 2),
                "line_total": line_total,
                "image": image,
                "color": row["c"],
                "size": row["s"],
                "variant_id": row["v"] or None,
                "available": available,
            }
        )
    return {"items": items, "total": round(total, 2), "count": len(items)}


def _unpack(token):
    try:
        packed = loads(token, salt=SALT, max_age=MAX_AGE)
    except SignatureExpired:
        return None, "اللينك ده خلّص، اطلب من صاحبك يشارك الكارت تاني"
    except BadSignature:
        return None, "اللينك مش صحيح"
    if not isinstance(packed, list) or not packed:
        return None, "اللينك مش صحيح"
    return packed, None


@csrf_exempt
def share_cart_create(request):
    if request.method != "POST":
        return _error("الطريقة دي مش مدعومة", 405)
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return _error("بيانات الكارت مش مظبوطة", 400)
    cleaned, message = _clean_items(body.get("items") if isinstance(body, dict) else None)
    if cleaned is None:
        return _error(message, 400)
    token = dumps(cleaned, salt=SALT, compress=True)
    if len(token) > 1800:
        return _error("الكارت كبير أوي على رسالة واحدة، شيل بعض المنتجات وشارك الباقي", 400)
    quoted = quote(token, safe="")
    page_url = request.build_absolute_uri(f"/c/{quoted}/")
    return JsonResponse(
        {"token": token, "url": page_url, "app_url": f"aswaq://cart/{quoted}"},
        json_dumps_params={"ensure_ascii": False},
    )


def share_cart_json(request, token):
    packed, message = _unpack(token)
    if packed is None:
        return _error(message, 404)
    return JsonResponse(resolve_cart(request, packed), json_dumps_params={"ensure_ascii": False})


def share_cart_page(request, token):
    packed, message = _unpack(token)
    if packed is None:
        html = _page(title="أسواق مذهلة", intro=message, items=[], total=0, image="", app_link=PLAY_STORE, page_url=request.build_absolute_uri(), missing=True)
        return HttpResponse(html, status=404, content_type="text/html; charset=utf-8")
    data = resolve_cart(request, packed)
    image = next((item["image"] for item in data["items"] if item["image"]), "")
    names = "، ".join(item["name"] for item in data["items"][:4] if item["name"])
    quoted = quote(token, safe="")
    html = _page(
        title="كارت من أسواق مذهلة",
        intro=names or "منتجات مختارة",
        items=data["items"],
        total=data["total"],
        image=image,
        app_link=f"aswaq://cart/{quoted}",
        page_url=request.build_absolute_uri(),
        missing=False,
    )
    return HttpResponse(html, content_type="text/html; charset=utf-8")


def _cards(items):
    blocks = []
    for item in items:
        name = escape(item["name"])
        image = escape(item["image"])
        color = escape(item["color"])
        size = escape(item["size"])
        options = " • ".join(part for part in (color, size) if part)
        option_html = f'<p class="meta">{options}</p>' if options else ""
        picture = f'<img src="{image}" alt="{name}">' if image else '<div class="placeholder">أسواق مذهلة</div>'
        if item["available"]:
            price = f'{item["line_total"]:.2f} ج.م'
            state = f'×{item["quantity"]}'
        else:
            price = "غير متاح"
            state = "متوقف"
        blocks.append(
            f"""
            <article>
              {picture}
              <div>
                <h2>{name}</h2>
                {option_html}
                <p class="price"><span>{escape(state)}</span> {escape(price)}</p>
              </div>
            </article>
            """
        )
    return "".join(blocks)


def _page(title, intro, items, total, image, app_link, page_url, missing):
    safe_title = escape(title)
    safe_intro = escape(intro)
    safe_image = escape(image)
    safe_app = escape(app_link)
    safe_page = escape(page_url)
    safe_store = escape(PLAY_STORE)
    safe_total = escape(f"{total:.2f} ج.م")
    body = (
        f"""
        {_cards(items)}
        <div class="sheet">
          <p class="sum">الإجمالي <strong>{safe_total}</strong></p>
          <p class="note">الأسعار للمنتجات المتاحة فقط، والتوصيل يتحسب عند الطلب.</p>
          <a class="open" id="open-app" href="{safe_app}">فتح الكارت في التطبيق</a>
          <a class="store" href="{safe_store}">تحميل التطبيق من جوجل بلاي</a>
        </div>
        """
        if not missing
        else f"""
        <div class="sheet alone">
          <p class="brand">أسواق مذهلة</p>
          <h1>{safe_intro}</h1>
          <a class="store" href="{safe_store}">تحميل التطبيق</a>
        </div>
        """
    )
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{safe_title}</title>
  <meta name="description" content="{safe_intro}">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="أسواق مذهلة">
  <meta property="og:title" content="{safe_title}">
  <meta property="og:description" content="{safe_intro}">
  <meta property="og:url" content="{safe_page}">
  <meta property="og:image" content="{safe_image}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{safe_title}">
  <meta name="twitter:description" content="{safe_intro}">
  <meta name="twitter:image" content="{safe_image}">
  <style>
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: Tahoma, Arial, sans-serif; background: #f4f7f8; color: #102027; }}
    header {{ background: #073b4c; color: white; padding: 22px 16px 18px; }}
    header p {{ margin: 0; color: #ffd166; font-weight: 800; font-size: 13px; }}
    header h1 {{ margin: 6px 0 0; font-size: 22px; }}
    article {{ display: grid; grid-template-columns: 96px 1fr; gap: 12px; margin: 12px 16px; background: white; border-radius: 18px; overflow: hidden; box-shadow: 0 8px 22px rgba(7,59,76,.06); }}
    article img, .placeholder {{ width: 96px; height: 96px; object-fit: cover; background: #e7eeef; }}
    .placeholder {{ display: grid; place-items: center; color: #073b4c; font-size: 11px; font-weight: 800; text-align: center; }}
    article div {{ padding: 10px 12px 10px 0; }}
    h2 {{ margin: 0; font-size: 15px; line-height: 1.4; }}
    .meta {{ margin: 4px 0 0; color: #607d8b; font-size: 12px; }}
    .price {{ margin: 8px 0 0; font-weight: 800; }}
    .price span {{ background: #e7eeef; color: #073b4c; border-radius: 8px; padding: 2px 8px; margin-left: 6px; font-size: 12px; }}
    .sheet {{ margin: 8px 16px 28px; padding: 16px; background: white; border-radius: 18px; }}
    .alone {{ margin-top: 24px; }}
    .sum {{ margin: 0; font-size: 18px; }}
    .note {{ color: #607d8b; font-size: 13px; line-height: 1.5; }}
    a {{ display: block; text-align: center; text-decoration: none; border-radius: 14px; padding: 14px; font-weight: 800; margin-top: 10px; }}
    .open {{ background: #073b4c; color: white; }}
    .store {{ background: #e8f4f7; color: #073b4c; }}
    .brand {{ margin: 0; color: #5f7a84; font-weight: 700; }}
  </style>
</head>
<body>
  <header>
    <p>أسواق مذهلة</p>
    <h1>{safe_title}</h1>
  </header>
  {body}
  <script>
    var open = document.getElementById('open-app');
    if (open) {{
      open.addEventListener('click', function (event) {{
        event.preventDefault();
        window.location = open.getAttribute('href');
      }});
    }}
  </script>
</body>
</html>"""
