import sqlite3

db = sqlite3.connect('pgbuddy.db')
for row in db.execute('SELECT sql FROM sqlite_master WHERE sql IS NOT NULL'):
    print(row[0])
db.close()
