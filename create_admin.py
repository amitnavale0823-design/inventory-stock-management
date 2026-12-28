import getpass
import sys

import mysql.connector
from werkzeug.security import generate_password_hash

from app import get_db_connection


def main():
    username = input("Username: ").strip()
    password = getpass.getpass("Password: ")

    if not username or not password:
        print("Username and password cannot be empty.")
        return 1

    password_hash = generate_password_hash(password)

    try:
        connection = get_db_connection()
        try:
            cursor = connection.cursor(dictionary=True)
            try:
                cursor.execute(
                    "SELECT COUNT(*) AS admin_count "
                    "FROM users WHERE role = 'admin'"
                )
                if cursor.fetchone()["admin_count"] > 0:
                    print("An admin account already exists.")
                    return 1

                cursor.execute(
                    "SELECT id FROM users WHERE username = %s",
                    (username,),
                )
                if cursor.fetchone():
                    print("That username already exists.")
                    return 1

                cursor.execute(
                    "INSERT INTO users (username, password_hash, role) "
                    "VALUES (%s, %s, 'admin')",
                    (username, password_hash),
                )
                connection.commit()
            finally:
                cursor.close()
        finally:
            connection.close()
    except mysql.connector.Error as error:
        print(f"Database error: {error}")
        return 1

    print(f"Admin account '{username}' created.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
