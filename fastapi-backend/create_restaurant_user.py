
from datetime import datetime, timezone
from getpass import getpass

from app.database.connection import connect_to_mongodb, get_database
from app.services.auth_service import hash_password

connect_to_mongodb()
db = get_database()

# Find the existing restaurant
restaurant = db.restaurants.find_one({"name": "La Trattoria"})

if not restaurant:
    print("Restaurant not found!")
else:
    name = input("Restaurant account name: ").strip()
    email = input("Restaurant login email: ").lower().strip()
    password = getpass("Create password: ")

    if db.users.find_one({"email": email}):
        print("This email is already registered!")
    else:
        user = {
            "name": name,
            "email": email,
            "password": hash_password(password),
            "role": "restaurant",
            "restaurantId": restaurant["_id"],
            "isActive": True,
            "createdAt": datetime.now(timezone.utc)
        }

        result = db.users.insert_one(user)

        print("\nRestaurant account created successfully!")
        print("User ID:", result.inserted_id)
        print("Restaurant:", restaurant["name"])

from app.database.connection import close_mongodb_connection
close_mongodb_connection()
