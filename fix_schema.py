import sqlite3

db_path = "d:/Projects/4rt Sem Project/pgbuddy_python_app/pgbuddy.db"

def fix_schema():
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = OFF;")
    
    tables_to_fix = [
        "pgs",
        "enrollments",
        "owner_messages",
        "complaints",
        "enrollment_requests"
    ]

    for table in tables_to_fix:
        # Rename to old
        conn.execute(f"ALTER TABLE {table} RENAME TO {table}_old;")
        
    # Recreate the tables using the exact schema but with 'users' instead of 'users_old'
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS pgs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_id INTEGER,
            name TEXT NOT NULL,
            area TEXT NOT NULL,
            city TEXT NOT NULL,
            rent INTEGER NOT NULL,
            facilities TEXT,
            gender TEXT NOT NULL,
            vacant_seats INTEGER NOT NULL DEFAULT 0,
            warden_contact TEXT,
            owner_contact TEXT,
            lat REAL,
            lng REAL,
            image_urls TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS enrollments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER NOT NULL,
            student_id INTEGER NOT NULL,
            student_name TEXT NOT NULL,
            contact TEXT NOT NULL,
            email TEXT NOT NULL,
            college TEXT NOT NULL,
            college_id TEXT NOT NULL,
            college_id_image TEXT NOT NULL,
            address TEXT NOT NULL,
            parents_name TEXT NOT NULL,
            parents_contact TEXT NOT NULL,
            nearby_hospital_name TEXT DEFAULT '',
            nearby_hospital_contact TEXT DEFAULT '',
            enrolled_at TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE,
            FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS owner_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            enrollment_id INTEGER NOT NULL,
            owner_id INTEGER NOT NULL,
            text TEXT NOT NULL,
            sent_at TEXT NOT NULL,
            FOREIGN KEY (enrollment_id) REFERENCES enrollments(id) ON DELETE CASCADE,
            FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS complaints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            pg_id INTEGER,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            pg_name TEXT,
            type TEXT NOT NULL,
            message TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pending',
            owner_note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE SET NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS enrollment_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pg_id INTEGER NOT NULL,
            student_id INTEGER NOT NULL,
            student_name TEXT NOT NULL,
            contact TEXT NOT NULL,
            email TEXT NOT NULL,
            college TEXT NOT NULL,
            college_id TEXT NOT NULL,
            college_id_image TEXT NOT NULL,
            address TEXT NOT NULL,
            parents_name TEXT NOT NULL,
            parents_contact TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pending',
            requested_at TEXT NOT NULL,
            responded_at TEXT,
            owner_note TEXT DEFAULT '',
            FOREIGN KEY (pg_id) REFERENCES pgs(id) ON DELETE CASCADE,
            FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE
        );
    """)

    # Copy data back and drop old tables
    for table in tables_to_fix:
        conn.execute(f"INSERT INTO {table} SELECT * FROM {table}_old;")
        conn.execute(f"DROP TABLE {table}_old;")
        
    conn.commit()
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.close()
    print("Schema fixed.")

if __name__ == "__main__":
    fix_schema()
