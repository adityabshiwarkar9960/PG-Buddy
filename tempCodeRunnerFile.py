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
