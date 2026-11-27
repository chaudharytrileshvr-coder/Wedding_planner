"""Usage: python create_admin.py "Admin Name" admin@example.com password123"""
import sys
from werkzeug.security import generate_password_hash
from db import query

if len(sys.argv) != 4:
    sys.exit(__doc__)
name, email, pw = sys.argv[1:]
query("INSERT INTO users (name,email,password_hash,role) VALUES (%s,%s,%s,'admin') "
      "ON DUPLICATE KEY UPDATE role='admin', password_hash=VALUES(password_hash)",
      (name, email.lower(), generate_password_hash(pw)), None)
print("Admin ready:", email)
