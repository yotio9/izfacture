from django.contrib.auth import get_user_model
from django.utils.deprecation import MiddlewareMixin

from .models import Profile


class DemoUserMiddleware(MiddlewareMixin):
    """Provide one local demo identity until Supabase auth is added."""

    # TODO Phase 4: supprimer ce middleware lorsque Supabase Auth sera intégré.
    def process_request(self, request):
        user, _ = get_user_model().objects.get_or_create(
            username="demo",
            defaults={
                "email": "demo@korafacture.local",
                "first_name": "Aminata",
                "last_name": "Mensah",
            },
        )
        Profile.objects.get_or_create(
            user=user,
            defaults={
                "email": user.email,
                "company_name": "Kora Studio",
                "phone": "+225 07 08 12 34 56",
            },
        )
        request.user = user
