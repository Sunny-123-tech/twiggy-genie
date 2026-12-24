CREATE TABLE IF NOT EXISTS users(
 id TEXT PRIMARY KEY, email TEXT UNIQUE, salt BLOB, password TEXT, profile TEXT NOT NULL,
 revision INTEGER NOT NULL DEFAULT 0, limits TEXT NOT NULL DEFAULT '{}', memory TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS sessions(
 hash TEXT PRIMARY KEY, uid TEXT NOT NULL REFERENCES users(id), expires REAL NOT NULL);
CREATE INDEX IF NOT EXISTS session_expiry ON sessions(expires);
CREATE TABLE IF NOT EXISTS restaurants(
 id TEXT PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL, cuisine TEXT NOT NULL,
 lat REAL, lng REAL, rating REAL, open_hours TEXT, is_open INTEGER NOT NULL, price_band INTEGER);
CREATE INDEX IF NOT EXISTS by_city ON restaurants(city,is_open);
CREATE TABLE IF NOT EXISTS dishes(
 id TEXT PRIMARY KEY, restaurant_id TEXT NOT NULL REFERENCES restaurants(id), name TEXT NOT NULL,
 veg_type TEXT, jain_friendly INTEGER, spice_level INTEGER, allergens TEXT NOT NULL,
 price INTEGER NOT NULL CHECK(price>0), prep_minutes INTEGER, rating REAL);
CREATE INDEX IF NOT EXISTS by_kitchen ON dishes(restaurant_id);
CREATE TABLE IF NOT EXISTS cart(
 uid TEXT NOT NULL REFERENCES users(id), dish_id TEXT NOT NULL REFERENCES dishes(id),
 quantity INTEGER CHECK(quantity BETWEEN 1 AND 100), PRIMARY KEY(uid,dish_id));
CREATE TABLE IF NOT EXISTS previews(
 hash TEXT PRIMARY KEY, uid TEXT UNIQUE NOT NULL REFERENCES users(id), snapshot TEXT NOT NULL,
 expires INTEGER NOT NULL, stage INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS orders(
 id TEXT PRIMARY KEY, uid TEXT NOT NULL REFERENCES users(id), receipt TEXT NOT NULL, created REAL NOT NULL,
 cancelled INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS history ON orders(uid,created DESC);
CREATE TABLE IF NOT EXISTS pending(
 uid TEXT PRIMARY KEY REFERENCES users(id), stage INTEGER NOT NULL, revision INTEGER NOT NULL, proof TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS invites(
 hash TEXT PRIMARY KEY, uid TEXT NOT NULL UNIQUE REFERENCES users(id), expires INTEGER NOT NULL);
