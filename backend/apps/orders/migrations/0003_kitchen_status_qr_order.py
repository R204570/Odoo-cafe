# Generated migration for kitchen_status and is_qr_order fields

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('orders', '0002_order_floor_order_order_table'),
    ]

    operations = [
        migrations.AddField(
            model_name='order',
            name='kitchen_status',
            field=models.CharField(
                choices=[
                    ('pending', 'Pending'),
                    ('in_progress', 'In Progress'),
                    ('ready', 'Ready'),
                    ('completed', 'Completed'),
                ],
                default='pending',
                max_length=50
            ),
        ),
        migrations.AddField(
            model_name='order',
            name='is_qr_order',
            field=models.BooleanField(default=False),
        ),
    ]
