"""
Create a driver, restaurant or admin account (registration only makes customers).

  python -m app.scripts.create_user driver  driver@test.com  Driver@123 "Test Driver"
  python -m app.scripts.create_user admin   admin@test.com   Admin@123  "Admin"
  python -m app.scripts.create_user restaurant spice@test.com Spice@123 "Spice" <restaurantId>
"""
import sys

from bson import ObjectId

from app.database.connection import (close_mongodb_connection, connect_to_mongodb,
                                     get_database)
from app.services.auth_service import hash_password


def main(args):
    if len(args) < 4 or args[0] not in ("driver", "restaurant", "admin"):
        sys.exit(__doc__)
    role, email, password, name = args[:4]
    user = {"name": name, "email": email.lower(), "password": hash_password(password),
            "role": role, "isActive": True}

    connect_to_mongodb()
    db = get_database()
    try:
        if db.users.find_one({"email": user["email"]}):
            sys.exit("A user with that email already exists")
        if role == "restaurant":
            if len(args) < 5 or not ObjectId.is_valid(args[4]) \
                    or not db.restaurants.find_one({"_id": ObjectId(args[4])}):
                ids = [f'{r["_id"]}  {r["name"]}' for r in db.restaurants.find()]
                sys.exit("Pass a valid restaurantId:\n" + "\n".join(ids))
            user["restaurantId"] = ObjectId(args[4])
        if role == "driver":
            user.update(isOnline=False, isAvailable=True, currentWorkload=0,
                        vehicleType="BIKE", rating=5)
        print(f"Created {role} {email} with id {db.users.insert_one(user).inserted_id}")
    finally:
        close_mongodb_connection()


if __name__ == "__main__":
    main(sys.argv[1:])
