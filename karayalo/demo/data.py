"""The demo's people and items. Every person is invented, and example.org never delivers email."""

OPERATOR = "operator@example.org"

NOTICE = (
    "This site is still being built and tested. The items, people and reviews are examples, "
    "not real offers."
)

# name: (area, latitude, longitude, about)
PEOPLE = {
    "Ayesha": ("F-8", "33.71", "73.04", "I lend the clothes from our family weddings."),
    "Bilal": ("Saddar", "33.60", "73.05", "Music and film nights. Ask me how anything works."),
    "Maria": ("E-11", "33.70", "72.98", "Hiking most weekends, so my gear is free on weekdays."),
    "Daniel": ("I-8", "33.67", "73.07", "I fix things and own too many tools."),
    "Zara": ("G-11", "33.67", "72.99", "Student. I borrow more than I lend."),
    "Hamza": ("Bahria Town", "33.52", "73.09", ""),
}

# key: (owner, category, title, condition, description, price, deposit, cost, answers)
ITEMS = {
    "suit": (
        "Ayesha",
        "event-clothing",
        "Charcoal two-piece suit",
        "like_new",
        "Jacket and trousers, worn twice. Dry cleaned after every rental.\n\n"
        "There is a small mark inside the left cuff.",
        (1000, 5000, 25000),
        {"Size": "M", "Made for": "Men", "Colour": "Charcoal"},
    ),
    "dress": (
        "Ayesha",
        "event-clothing",
        "Red wedding dress with gold embroidery",
        "good",
        "Floor length, with the matching scarf. Hang it up and do not iron the embroidery.",
        (1800, 9000, 45000),
        {"Size": "S", "Made for": "Women", "Colour": "Red"},
    ),
    "speaker": (
        "Bilal",
        "sound-light",
        "Portable party speaker with lights",
        "good",
        "Loud enough for a living room or a small garden. Comes with its charger.",
        (1200, 6000, 30000),
        {},
    ),
    "projector": (
        "Bilal",
        "sound-light",
        "Projector for film nights",
        "good",
        "Works best after dark. HDMI cable and remote included.",
        (1500, 8000, 40000),
        {},
    ),
    "tent": (
        "Maria",
        "camping-outdoors",
        "Four-person tent",
        "good",
        "Stays dry in heavy rain. Please dry it before you pack it.",
        (800, 4000, 20000),
        {},
    ),
    "suitcase": (
        "Maria",
        "something-else",
        "Large suitcase, 75 cm",
        "worn",
        "Scratched on the outside. The wheels and the lock work well.",
        (300, 1500, 8000),
        {},
    ),
    "drill": (
        "Daniel",
        "tools",
        "Cordless drill with battery",
        "good",
        "Comes with a set of wood and wall bits in a case.",
        (500, 3000, 15000),
        {},
    ),
    "ladder": (
        "Daniel",
        "tools",
        "Wooden step ladder",
        "good",
        "Reaches a normal ceiling. Fits in most cars with the back seat down.",
        (0, 2000, 9000),
        {},
    ),
    "grill": (
        "Daniel",
        "cooking-serving",
        "Charcoal grill",
        "worn",
        "Enough for ten people. Clean it before you bring it back. Charcoal is not included.",
        (600, 2500, 12000),
        {},
    ),
    "chairs": (
        "Hamza",
        "party-events",
        "Ten white event chairs",
        "good",
        "White covers are included. They stack, so one car is enough.",
        (1000, 5000, 30000),
        {},
    ),
    "pot": (
        "Hamza",
        "cooking-serving",
        "Large cooking pot, 20 litres",
        "good",
        "For cooking at gatherings of 30 or more. Heavy, so bring a car.",
        (400, 2000, 10000),
        {},
    ),
    "chess": (
        "Zara",
        "games-hobbies",
        "Wooden chess set",
        "like_new",
        "All the pieces are there, so please count them.",
        (0, 1000, 5000),
        {},
    ),
}

# Rentals that are over: item, borrower, days ago it started, length, then the two reviews as
# (stars, words): first by the borrower, then by the owner.
PAST = [
    ("drill", "Zara", 60, 2, (5, "The battery was full. Easy to meet."), (5, "On time.")),
    ("tent", "Hamza", 48, 3, (4, "Dry all night. One peg was missing."), (5, "Came back clean.")),
    ("suit", "Hamza", 40, 3, (5, "Fitted well and looked new."), (4, "Returned a little late.")),
    ("speaker", "Zara", 33, 2, (5, "Bilal showed me how to set it up."), (5, "Careful with it.")),
    ("ladder", "Ayesha", 25, 1, (5, "Just what I needed for the lights."), None),
    ("grill", "Maria", 20, 2, (4, "Works well. Buy extra charcoal."), (5, "Spotless.")),
]
