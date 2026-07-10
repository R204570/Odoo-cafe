"""Development convenience override of ``runserver``.

Plain ``python manage.py runserver`` normally binds to 127.0.0.1, which is only
reachable on this machine — so table QR codes (which point at the LAN IP) fail
from a phone. This override binds to ``0.0.0.0`` by default so the dev server is
reachable across the local network, and prints the network URL on startup.

Only affects the dev server; production is served by gunicorn.
"""

from django.contrib.staticfiles.management.commands.runserver import (
    Command as StaticfilesRunserverCommand,
)


class Command(StaticfilesRunserverCommand):
    # Bind to all interfaces by default (was 127.0.0.1).
    default_addr = "0.0.0.0"

    def inner_run(self, *args, **options):
        # Show the address a phone on the same Wi-Fi should use.
        try:
            import socket
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            lan_ip = s.getsockname()[0]
            s.close()
            self.stdout.write(self.style.SUCCESS(
                f"\n  Network URL (use this for QR / phone access): "
                f"http://{lan_ip}:{self.port}/\n"
            ))
        except Exception:
            pass
        super().inner_run(*args, **options)
