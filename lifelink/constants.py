"""Demo data. The medical rules here are simplified for a student project."""

# Who can receive red cells from whom: patient group -> allowed donor groups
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
BLOOD_GROUPS = list(COMPATIBLE)

# City -> (latitude, longitude)
CITIES = {
    "Karachi": (24.86, 67.01), "Hyderabad": (25.40, 68.36), "Sukkur": (27.71, 68.85),
    "Quetta": (30.18, 66.98), "Multan": (30.16, 71.52), "Lahore": (31.52, 74.36),
    "Faisalabad": (31.42, 73.09), "Rawalpindi": (33.57, 73.02),
    "Islamabad": (33.68, 73.05), "Peshawar": (34.02, 71.52),
}
URGENCY = ["Normal", "Critical"]
DONATION_GAP_DAYS = 90  # demo value, real rules differ between blood banks
