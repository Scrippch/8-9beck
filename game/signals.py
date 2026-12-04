from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import UserProfile


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_profile(sender, instance, created, raw, using, **kwargs):
    if created and not raw:
        UserProfile.objects.using(using).create(user=instance)
