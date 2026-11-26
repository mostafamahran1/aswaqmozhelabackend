from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('allproducts', '0004_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='ProductVisual',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('model_name', models.CharField(max_length=50)),
                ('product_id', models.PositiveIntegerField()),
                ('signature', models.CharField(max_length=160)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.AddIndex(
            model_name='productvisual',
            index=models.Index(fields=['model_name'], name='visual_model_idx'),
        ),
        migrations.AddConstraint(
            model_name='productvisual',
            constraint=models.UniqueConstraint(fields=('model_name', 'product_id'), name='visual_product_unique'),
        ),
    ]
