CREATE DATABASE IF NOT EXISTS wedding_planner CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE wedding_planner;

CREATE TABLE IF NOT EXISTS users (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    name          VARCHAR(100)  NOT NULL,
    email         VARCHAR(150)  NOT NULL UNIQUE,
    phone         VARCHAR(20),
    password_hash VARCHAR(255)  NOT NULL,
    role          ENUM('user','admin') NOT NULL DEFAULT 'user',
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS services (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    name        VARCHAR(120) NOT NULL,
    category    VARCHAR(60)  NOT NULL,          -- e.g. Venue, Catering, Photography
    description TEXT,
    price       DECIMAL(10,2) NOT NULL DEFAULT 0,
    image_url   VARCHAR(500),
    is_active   TINYINT(1) NOT NULL DEFAULT 1,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS bookings (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    user_id     INT NOT NULL,
    service_id  INT NULL,
    event_date  DATE NOT NULL,
    venue       VARCHAR(200),
    guest_count INT DEFAULT 0,
    budget      DECIMAL(12,2) DEFAULT 0,
    notes       TEXT,
    status      ENUM('pending','confirmed','cancelled','completed') NOT NULL DEFAULT 'pending',
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id)    REFERENCES users(id)    ON DELETE CASCADE,
    FOREIGN KEY (service_id) REFERENCES services(id) ON DELETE SET NULL,
    INDEX idx_service_date (service_id, event_date)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS guests (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    booking_id INT NOT NULL,
    name       VARCHAR(100) NOT NULL,
    phone      VARCHAR(20),
    email      VARCHAR(150),
    rsvp       ENUM('pending','accepted','declined') NOT NULL DEFAULT 'pending',
    FOREIGN KEY (booking_id) REFERENCES bookings(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS contact_messages (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    name       VARCHAR(100) NOT NULL,
    email      VARCHAR(150) NOT NULL,
    message    TEXT NOT NULL,
    is_read    TINYINT(1) NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- Sample services
INSERT INTO services (name, category, description, price) VALUES
('Grand Banquet Hall',   'Venue',       'Air-conditioned hall for up to 500 guests', 150000),
('Royal Catering',       'Catering',    'Veg & non-veg buffet, per 100 guests',       60000),
('Candid Photography',   'Photography', 'Full-day photo + video coverage',            45000),
('Floral Decoration',    'Decor',       'Stage, mandap and entrance decoration',      35000),
('Bridal Makeup Artist', 'Makeup',      'Bridal + family makeup',                     20000),
('DJ & Sound',           'Music',       'DJ, lights and sound system',                25000);
