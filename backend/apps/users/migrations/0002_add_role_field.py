# Generated migration to add role field

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='role',
            field=models.CharField(
                choices=[('admin', 'Administrator'), ('staff', 'Staff Member'), ('kitchen', 'Kitchen Staff')],
                default='staff',
                help_text='Designates the user role/type.',
                max_length=20,
                verbose_name='User Role'
            ),
        ),
    ]
