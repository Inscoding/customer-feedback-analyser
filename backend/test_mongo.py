from pymongo import MongoClient
import os
from dotenv import load_dotenv
load_dotenv()
uri = os.getenv("MONGO_URI") or os.getenv("MONGODB_URL")
print("Using URI:", uri)
client = MongoClient(uri, serverSelectionTimeoutMS=5000)
try:
    print("server_info:", client.server_info())
    print("OK - connected")
except Exception as e:
    print("Connect error:", repr(e))
