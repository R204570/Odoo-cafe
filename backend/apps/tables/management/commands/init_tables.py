from django.core.management.base import BaseCommand
from apps.tables.models import Floor, Table


class Command(BaseCommand):
    help = 'Initialize default floors and tables for POS system'

    def add_arguments(self, parser):
        parser.add_argument(
            '--floor-name',
            type=str,
            default='Main Floor',
            help='Name of the floor to create'
        )
        parser.add_argument(
            '--table-count',
            type=int,
            default=5,
            help='Number of tables to create'
        )

    def handle(self, *args, **options):
        floor_name = options['floor_name']
        table_count = options['table_count']

        # Create or get floor
        floor, created = Floor.objects.get_or_create(
            name=floor_name,
            defaults={'description': f'{floor_name} - Default POS Floor'}
        )

        if created:
            self.stdout.write(
                self.style.SUCCESS(f'✅ Created floor: {floor_name}')
            )
        else:
            self.stdout.write(
                self.style.WARNING(f'⚠️  Floor already exists: {floor_name}')
            )

        # Create tables
        created_count = 0
        existing_count = 0

        for i in range(1, table_count + 1):
            table, created = Table.objects.get_or_create(
                floor=floor,
                table_number=i,
                defaults={
                    'seating_capacity': 4,
                    'position_x': (i - 1) % 3 * 100,
                    'position_y': (i - 1) // 3 * 100,
                }
            )

            if created:
                created_count += 1
            else:
                existing_count += 1

        self.stdout.write(
            self.style.SUCCESS(f'✅ Created {created_count} new tables')
        )
        if existing_count > 0:
            self.stdout.write(
                self.style.WARNING(f'⚠️  {existing_count} tables already exist')
            )

        self.stdout.write(
            self.style.SUCCESS(f'\n✨ Initialization complete! {floor.name} now has {floor.tables.count()} tables')
        )
