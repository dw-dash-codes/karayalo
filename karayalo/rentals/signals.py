from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import ConditionPhoto


@receiver(post_delete, sender=ConditionPhoto)
def remove_photo_file(instance, **kwargs):
    storage, name = instance.image.storage, instance.image.name
    transaction.on_commit(lambda: storage.delete(name))
