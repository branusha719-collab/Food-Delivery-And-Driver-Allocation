
import os
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()

client = None
database = None


def connect_to_mongodb():
    global client, database

    mongodb_url = os.getenv("MONGODB_URL")

    if not mongodb_url:
        raise ValueError("MONGODB_URL not found in .env file")

    client = MongoClient(mongodb_url)

    # Test MongoDB connection
    client.admin.command("ping")

    database = client["food_delivery"]

    print("MongoDB connected successfully!")


def get_database():
    return database


def close_mongodb_connection():
    global client, database

    if client:
        client.close()
        client = None
        database = None

    print("MongoDB connection closed.")
