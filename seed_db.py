"""
Run this once locally to create a sample students.db for testing.
Usage: python seed_db.py
"""
import sqlite3

conn = sqlite3.connect("students.db")
cur  = conn.cursor()

cur.execute("""
    CREATE TABLE IF NOT EXISTS students (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        name       TEXT,
        marks      INTEGER,
        department TEXT
    )
""")

students = [
    ("Asha",    85, "CSE"),
    ("Rahul",   70, "ECE"),
    ("Priya",   90, "CSE"),
    ("Kiran",   60, "EEE"),
    ("Divya",   78, "CSE"),
    ("Arjun",   55, "ECE"),
    ("Sneha",   92, "EEE"),
    ("Vikram",  66, "CSE"),
    ("Meena",   88, "ECE"),
    ("Suresh",  74, "EEE"),
]

cur.executemany(
    "INSERT INTO students (name, marks, department) VALUES (?,?,?)", students
)
conn.commit()
conn.close()

print("✅ students.db created with sample data.")