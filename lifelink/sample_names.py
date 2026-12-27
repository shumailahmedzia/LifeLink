"""Names used in the demo data.

The donors are fictional: common Pakistani names put together at random.
The hospitals really exist, but only their names and cities are real. They do not use
LifeLink, and every request, email address and phone number here is made up."""

# (email, name, city, verified). The first three have demo requests or a demo account.
HOSPITALS = [
    ("hospital@demo.test", "Aga Khan University Hospital", "Karachi", 1),
    ("clinic@demo.test", "Services Hospital", "Lahore", 0),
    ("lahore@demo.test", "Mayo Hospital", "Lahore", 1),
    ("jpmc@demo.test", "Jinnah Postgraduate Medical Centre", "Karachi", 1),
    ("indus@demo.test", "Indus Hospital", "Karachi", 1),
    ("civil@demo.test", "Civil Hospital Karachi", "Karachi", 1),
    ("skmch@demo.test", "Shaukat Khanum Memorial Cancer Hospital", "Lahore", 1),
    ("jinnah@demo.test", "Jinnah Hospital", "Lahore", 1),
    ("pims@demo.test", "Pakistan Institute of Medical Sciences", "Islamabad", 1),
    ("shifa@demo.test", "Shifa International Hospital", "Islamabad", 1),
    ("holyfamily@demo.test", "Holy Family Hospital", "Rawalpindi", 1),
    ("lrh@demo.test", "Lady Reading Hospital", "Peshawar", 1),
    ("nishtar@demo.test", "Nishtar Hospital", "Multan", 1),
    ("allied@demo.test", "Allied Hospital", "Faisalabad", 1),
    ("liaquat@demo.test", "Liaquat University Hospital", "Hyderabad", 1),
    ("sandeman@demo.test", "Sandeman Provincial Hospital", "Quetta", 1),
]
HOSPITAL_NAMES = {email: name for email, name, city, verified in HOSPITALS}

# What the first three were called in older databases
OLD_HOSPITAL_NAMES = {
    "hospital@demo.test": "Demo City Hospital",
    "clinic@demo.test": "Demo Care Clinic",
    "lahore@demo.test": "Demo Lahore Hospital",
}

DONOR_NAMES = [
    "Ayesha Siddiqui", "Bilal Ansari", "Hina Qureshi", "Faisal Memon", "Sana Tariq",
    "Usman Rafiq", "Gulalai Khattak", "Naveed Baloch", "Mehwish Gillani", "Hamza Randhawa",
    "Zainab Hashmi", "Omer Farooqi", "Rabia Naqvi", "Kashif Mehmood", "Iqra Shaikh",
    "Tariq Javed", "Sadia Bashir", "Danish Rizvi", "Nida Kiani", "Waqas Butt",
    "Farah Bukhari", "Imran Soomro", "Palwasha Afridi", "Asad Jatoi", "Maham Zaidi",
    "Shahzaib Mirza", "Komal Lakhani", "Junaid Abbasi", "Areeba Khan", "Adeel Chaudhry",
    "Saima Arshad", "Rehan Usmani", "Bushra Satti", "Hassan Dar", "Uzma Khakwani",
    "Fahad Jafri", "Laiba Yousafzai", "Salman Talpur", "Anum Merchant", "Zeeshan Malik",
    "Kiran Pervaiz", "Haris Awan", "Mahnoor Alvi", "Talha Sheikh", "Amna Nadeem",
    "Yasir Kazmi", "Sidra Raja", "Moiz Ahmed", "Nimra Hayat", "Arslan Farooq",
]


def name_sample_donors(db):
    """Older databases call these donors "Sample Donor 1" to "Sample Donor 50".
    Gives them their names. Only the name changes, so their history is kept."""
    if not db.one("SELECT 1 FROM users WHERE name LIKE 'Sample Donor %'"):
        return
    for number, name in enumerate(DONOR_NAMES, start=1):
        db.execute("UPDATE users SET name=? WHERE role='donor' AND name=? AND email=?",
                   (name, f"Sample Donor {number}", f"donor{number}@demo.test"))


def add_sample_hospitals(db):
    """Adds the hospitals that are not in the database yet."""
    password = db.one("SELECT password FROM users ORDER BY id")["password"]
    for email, name, city, verified in HOSPITALS:
        if not db.one("SELECT 1 FROM users WHERE email=?", (email,)):
            db.execute("INSERT INTO users(role,name,email,password,city,phone,verified)"
                       " VALUES('hospital',?,?,?,?,'0300-0000000',?)",
                       (name, email, password, city, verified))


def update_sample_names(db):
    """Brings an older demo database up to date. Requests and history are kept."""
    name_sample_donors(db)
    for email, old in OLD_HOSPITAL_NAMES.items():
        db.execute("UPDATE users SET name=? WHERE email=? AND name=?",
                   (HOSPITAL_NAMES[email], email, old))
    # This account exists only when the sample data was added
    if db.one("SELECT 1 FROM users WHERE email='lahore@demo.test'"):
        add_sample_hospitals(db)
