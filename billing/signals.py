from django.db.models.signals import pre_delete
from django.dispatch import receiver

from billing.models import Profile
from billing.services.logo_storage import delete_profile_logo


@receiver(pre_delete, sender=Profile)
def remove_profile_logo(sender, instance, **kwargs):
    delete_profile_logo(instance)
