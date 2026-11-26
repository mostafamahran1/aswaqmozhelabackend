def customer_status_message(order):
    """Arabic title and body for the customer when an order status changes."""
    number = order.id
    status = order.status
    if status == 'Shipped':
        window = _delivery_window(order)
        extra = f' {window}' if window else ''
        return (
            'أوردرك خرج للتوصيل',
            f'أوردر رقم {number} في الطريق ليك.{extra}',
        )
    if status == 'Delivered':
        return (
            'أوردرك وصل',
            f'أوردر رقم {number} اتسلّم. نتمنى يكون عجبك.',
        )
    if status == 'Canceled':
        return (
            'أوردرك اتلغى',
            f'أوردر رقم {number} اتلغى. لو محتاج مساعدة تقدر تكلمنا.',
        )
    return (
        'أوردرك بيتجهز',
        f'أوردر رقم {number} رجع يتجهز دلوقتي.',
    )


def _delivery_window(order):
    start = getattr(order, 'expected_delivery_start', None)
    end = getattr(order, 'expected_delivery_end', None)
    if not start or not end:
        return ''
    return f'التوصيل المتوقع من {start.strftime("%d/%m")} إلى {end.strftime("%d/%m")}.'
