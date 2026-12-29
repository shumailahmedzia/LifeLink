"""Fixed values used across the app.
The medical rules here are simplified."""

# Who can receive red cells from whom.
# Read it as: a patient with this group -> can get blood from these donor groups
COMPATIBLE = {
    "O-":  ["O-"],
    "O+":  ["O+", "O-"],
    "A-":  ["A-", "O-"],
    "A+":  ["A+", "A-", "O+", "O-"],
    "B-":  ["B-", "O-"],
    "B+":  ["B+", "B-", "O+", "O-"],
    "AB-": ["AB-", "A-", "B-", "O-"],
    "AB+": ["AB+", "AB-", "A+", "A-", "B+", "B-", "O+", "O-"],
}

# All eight groups, in the order they are shown on screen
BLOOD_GROUPS = list(COMPATIBLE)

# City -> (latitude, longitude). Used to work out distances.
CITIES = {
    "Karachi": (24.86, 67.01),
    "Hyderabad": (25.40, 68.36),
    "Sukkur": (27.71, 68.85),
    "Quetta": (30.18, 66.98),
    "Multan": (30.16, 71.52),
    "Lahore": (31.52, 74.36),
    "Faisalabad": (31.42, 73.09),
    "Rawalpindi": (33.57, 73.02),
    "Islamabad": (33.68, 73.05),
    "Peshawar": (34.02, 71.52),
}

URGENCY = ["Normal", "Critical"]

# State name in the code -> what people read on screen
STATE_LABELS = {
    "Pending": "Waiting for hospital",
    "Declined": "Not confirmed",
    "Open": "Looking for donor",
    "Matched": "Donor found",
    "Fulfilled": "Completed",
    "Cancelled": "Cancelled",
}

# A donor asked for these, but no hospital has confirmed them, so no donor was alerted
UNCONFIRMED = ("Pending", "Declined")

# Days a donor must rest between donations (simplified, real rules differ)
DONATION_GAP_DAYS = 90

# When a donor may come: the full hours from 9:00 to 17:00, up to a week ahead
DONATION_HOURS = range(9, 18)
DAYS_AHEAD = 7
