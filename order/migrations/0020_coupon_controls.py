from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('order', '0019_first_delivery_gift'),
    ]

    operations = [
        migrations.AddField(
            model_name='order',
            name='coupon_code',
            field=models.CharField(blank=True, default='', help_text='الكود اللي استخدمه العميل، ويفضل ظاهر حتى لو الكوبون اتمسح بعد كده.', max_length=50, verbose_name='البرومو كود'),
        ),
        migrations.AddField(
            model_name='coupon',
            name='category',
            field=models.CharField(blank=True, choices=[('', 'كل الأقسام'), ('Toys', 'اللعب'), ('Shein', 'الملابس'), ('Foods', 'الأكل'), ('Fav', 'الفاكهة والخضار'), ('Pharmacy', 'الصيدلية'), ('Phones', 'الموبايلات'), ('Spices', 'العطارة'), ('Supermarket', 'السوبر ماركت'), ('Veils', 'الطرح'), ('Socks', 'الشرابات'), ('Birthday', 'أعياد الميلاد'), ('Gifts', 'الهدايا'), ('Accessories', 'الإكسسوارات'), ('Library', 'المكتبة')], default='', help_text='سيبه فاضي لو الكود لكل الأقسام. لو اخترت قسم، الخصم يتحسب على منتجات القسم ده بس.', max_length=30, verbose_name='القسم'),
        ),
        migrations.AddField(
            model_name='coupon',
            name='max_uses',
            field=models.PositiveIntegerField(blank=True, help_text='عدد الاستخدام لكل العملاء سوا. سيبه فاضي لو مفيش سقف.', null=True, verbose_name='الحد العام'),
        ),
        migrations.AddField(
            model_name='coupon',
            name='max_uses_per_user',
            field=models.PositiveIntegerField(blank=True, default=1, help_text='1 يعني مرة واحدة لكل عميل. سيبه فاضي لو العميل يقدر يستخدمه بلا حد.', null=True, verbose_name='حد كل عميل'),
        ),
        migrations.AddField(
            model_name='coupon',
            name='starts_at',
            field=models.DateTimeField(blank=True, help_text='سيبه فاضي لو الكود شغال من دلوقتي.', null=True, verbose_name='يبدأ من'),
        ),
        migrations.AddField(
            model_name='couponusage',
            name='order',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='coupon_usages', to='order.order'),
        ),
        migrations.AlterUniqueTogether(
            name='couponusage',
            unique_together=set(),
        ),
    ]
