from django.core.management.base import BaseCommand

from allproducts.views import MODEL_MAPPING
from allproducts.visual_search import remember_product


class Command(BaseCommand):
    help = 'Build the photo-search index from product images.'

    def handle(self, *args, **options):
        seen = 0
        for model in MODEL_MAPPING.values():
            products = model.objects.exclude(primary_image='').exclude(primary_image__isnull=True).iterator()
            for product in products:
                remember_product(product)
                seen += 1
                if seen % 50 == 0:
                    self.stdout.write(f'indexed {seen}')
        self.stdout.write(self.style.SUCCESS(f'indexed {seen} products'))
