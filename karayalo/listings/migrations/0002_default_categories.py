from django.db import migrations

SIZE = ("Size", "XS\nS\nM\nL\nXL\nXXL\n3XL\nChildren's size", True)
FIT = ("Made for", "Men\nWomen\nChildren\nAnyone", True)

CATEGORIES = [
    ("Event clothing", "event-clothing", [SIZE, FIT, ("Colour", "", False)]),
    ("Shoes", "shoes", [("Size (EU)", "", True), FIT]),
    ("Bags and accessories", "bags-accessories", []),
    ("Party and event equipment", "party-events", []),
    ("Sound and light", "sound-light", []),
    ("Cooking and serving", "cooking-serving", []),
    ("Games and hobbies", "games-hobbies", []),
    ("Camping and outdoors", "camping-outdoors", []),
    ("Tools", "tools", []),
    ("Something else", "something-else", []),
]


def add_categories(apps, schema_editor):
    Category = apps.get_model("listings", "Category")
    Question = apps.get_model("listings", "CategoryQuestion")
    for position, (name, slug, questions) in enumerate(CATEGORIES):
        category = Category.objects.create(name=name, slug=slug, position=position)
        for order, (label, choices, required) in enumerate(questions):
            Question.objects.create(
                category=category,
                label=label,
                choices=choices,
                is_required=required,
                position=order,
            )


class Migration(migrations.Migration):
    dependencies = [("listings", "0001_initial")]

    operations = [migrations.RunPython(add_categories, migrations.RunPython.noop)]
