from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import ListingPhoto


@receiver(post_delete, sender=ListingPhoto)
def remove_photo_files(instance, **kwargs):
    """Deleting a photo or an item also deletes the picture files."""
    for file in (instance.image, instance.small):
        storage, name = file.storage, file.name
        transaction.on_commit(lambda storage=storage, name=name: storage.delete(name))
